from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    MAXIMUM_PAGE_RETRY_RECOVERIES,
    JobFailureReason,
    JobPageNotFoundError,
    JobState,
    PageFailureReason,
    PageNotFailedError,
    PageStatus,
)
from app.storage.repositories.job_repository import (
    JobRepository,
    NewJob,
)
from app.storage.repositories.page_repository import (
    PageKey,
    PageRepository,
    PreparedPage,
)

NEW_JOB = NewJob(upload_file_name="etude.pdf", pdf_sha256="a" * 64)
IMAGE_SHA256 = "1" * 64
QUEUE_TIME = datetime(2026, 12, 21, 3, 0, tzinfo=UTC)


@pytest.fixture
def repository(session: Session) -> PageRepository:
    return PageRepository(session=session)


def job_with_a_failed_page(*, session: Session, job_state: JobState) -> PageKey:
    """A job in `job_state` whose only page failed; return that page."""
    job = JobRepository(session=session).create_job(NEW_JOB)
    page = PageKey(job_id=job.id, page_number=1)
    prepared_page = PreparedPage(page=page, image_sha256=IMAGE_SHA256)
    page_repository = PageRepository(session=session)
    page_repository.save_prepared_page(prepared_page)
    page_repository.mark_page_failed(page=page, failure_reason=PageFailureReason.REFUSED)
    JobRepository(session=session).set_job_state(job_id=job.id, state=job_state)
    return page


def queued_retry(*, session: Session, queued_at: datetime) -> PageKey:
    """A job moved to `retrying_page` at `queued_at` with its failed page queued."""
    job = JobRepository(session=session).create_job(NEW_JOB)
    page = PageKey(job_id=job.id, page_number=1)
    page_repository = PageRepository(session=session)
    page_repository.save_prepared_page(PreparedPage(page=page, image_sha256=IMAGE_SHA256))
    page_repository.set_page_status(page=page, status=PageStatus.RETRY_QUEUED)
    JobRepository(session=session, clock=lambda: queued_at).set_job_state(
        job_id=job.id, state=JobState.RETRYING_PAGE
    )
    return page


def test_queueing_a_failed_page_clears_its_reason(
    session: Session, repository: PageRepository
) -> None:
    page = job_with_a_failed_page(session=session, job_state=JobState.RETRYING_PAGE)

    queued_page = repository.queue_page_retry(page)

    assert queued_page.status is PageStatus.RETRY_QUEUED
    assert queued_page.failure_reason is None
    assert repository.get_page(page) == queued_page


def test_queueing_a_retry_starts_the_retry_recovery_count_again(
    session: Session, repository: PageRepository
) -> None:
    page = job_with_a_failed_page(session=session, job_state=JobState.RETRYING_PAGE)
    for _ in range(MAXIMUM_PAGE_RETRY_RECOVERIES + 1):
        repository.set_page_status(page=page, status=PageStatus.READING)
        repository.recover_interrupted_page_retries()
    assert repository.get_page(page).failure_reason is PageFailureReason.WORKER_CRASHED

    queued_page = repository.queue_page_retry(page)

    assert queued_page.retry_recovery_count == 0


def test_a_page_that_is_not_failed_cannot_be_queued(
    session: Session, repository: PageRepository
) -> None:
    page = job_with_a_failed_page(session=session, job_state=JobState.RETRYING_PAGE)
    repository.set_page_status(page=page, status=PageStatus.OK)

    with pytest.raises(PageNotFailedError, match="ok"):
        repository.queue_page_retry(page)


def test_a_page_cannot_be_queued_twice(session: Session, repository: PageRepository) -> None:
    page = job_with_a_failed_page(session=session, job_state=JobState.RETRYING_PAGE)
    repository.queue_page_retry(page)

    with pytest.raises(PageNotFailedError):
        repository.queue_page_retry(page)


def test_queueing_an_unknown_page_is_not_found(
    session: Session, repository: PageRepository
) -> None:
    page = job_with_a_failed_page(session=session, job_state=JobState.RETRYING_PAGE)
    unknown_page = PageKey(job_id=page.job_id, page_number=2)

    with pytest.raises(JobPageNotFoundError):
        repository.queue_page_retry(unknown_page)


def test_claiming_moves_the_queued_page_to_reading(
    session: Session, repository: PageRepository
) -> None:
    page = queued_retry(session=session, queued_at=QUEUE_TIME)

    claimed_page = repository.claim_oldest_queued_page_retry()

    assert claimed_page is not None
    assert claimed_page.status is PageStatus.READING
    assert repository.get_page(page) == claimed_page


def test_a_claimed_retry_is_not_claimed_again(session: Session, repository: PageRepository) -> None:
    queued_retry(session=session, queued_at=QUEUE_TIME)
    repository.claim_oldest_queued_page_retry()

    assert repository.claim_oldest_queued_page_retry() is None


def test_the_retry_queued_first_is_claimed_first(
    session: Session, repository: PageRepository
) -> None:
    later_page = queued_retry(session=session, queued_at=QUEUE_TIME + timedelta(minutes=1))
    earlier_page = queued_retry(session=session, queued_at=QUEUE_TIME)

    claimed_page = repository.claim_oldest_queued_page_retry()

    assert claimed_page is not None
    assert claimed_page.job_id == earlier_page.job_id
    assert repository.get_page(later_page).status is PageStatus.RETRY_QUEUED


def test_a_queued_page_of_a_failed_job_is_never_claimed(
    session: Session, repository: PageRepository
) -> None:
    page = queued_retry(session=session, queued_at=QUEUE_TIME)
    JobRepository(session=session).mark_job_failed(
        job_id=page.job_id, failure_reason=JobFailureReason.INTERNAL_ERROR
    )

    assert repository.claim_oldest_queued_page_retry() is None


def test_nothing_is_claimed_without_a_queued_retry(repository: PageRepository) -> None:
    assert repository.claim_oldest_queued_page_retry() is None

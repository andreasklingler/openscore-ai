import pytest
from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    MAXIMUM_PAGE_RETRY_RECOVERIES,
    JobId,
    JobPage,
    JobState,
    PageFailureReason,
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


@pytest.fixture
def repository(session: Session) -> PageRepository:
    return PageRepository(session=session)


def prepared_job(*, session: Session, job_state: JobState) -> PageKey:
    """A job in `job_state` with one prepared page; return that page."""
    job = JobRepository(session=session).create_job(NEW_JOB)
    page = PageKey(job_id=job.id, page_number=1)
    prepared_page = PreparedPage(page=page, image_sha256=IMAGE_SHA256)
    PageRepository(session=session).save_prepared_page(prepared_page)
    JobRepository(session=session).set_job_state(job_id=job.id, state=job_state)
    return page


def interrupt_page_retry(*, repository: PageRepository, page: PageKey) -> None:
    """Put the page in `reading`, as a crash during its retry would leave it."""
    repository.set_page_status(page=page, status=PageStatus.READING)


def only_page(*, repository: PageRepository, job_id: JobId) -> JobPage:
    return repository.list_pages(job_id)[0]


def test_an_interrupted_retry_is_queued_again_and_counted(
    session: Session, repository: PageRepository
) -> None:
    page = prepared_job(session=session, job_state=JobState.RETRYING_PAGE)
    interrupt_page_retry(repository=repository, page=page)

    page_recovery = repository.recover_interrupted_page_retries()

    recovered_page = only_page(repository=repository, job_id=page.job_id)
    assert recovered_page.status is PageStatus.RETRY_QUEUED
    assert recovered_page.retry_recovery_count == 1
    assert page_recovery.requeued_pages == (recovered_page,)
    assert page_recovery.failed_pages == ()


def test_a_retry_that_would_be_recovered_a_third_time_fails_with_worker_crashed(
    session: Session, repository: PageRepository
) -> None:
    page = prepared_job(session=session, job_state=JobState.RETRYING_PAGE)
    for _ in range(MAXIMUM_PAGE_RETRY_RECOVERIES):
        interrupt_page_retry(repository=repository, page=page)
        repository.recover_interrupted_page_retries()
    interrupt_page_retry(repository=repository, page=page)

    page_recovery = repository.recover_interrupted_page_retries()

    failed_page = only_page(repository=repository, job_id=page.job_id)
    assert failed_page.status is PageStatus.FAILED
    assert failed_page.failure_reason is PageFailureReason.WORKER_CRASHED
    assert failed_page.retry_recovery_count == MAXIMUM_PAGE_RETRY_RECOVERIES
    assert page_recovery.failed_pages == (failed_page,)
    assert page_recovery.requeued_pages == ()


def test_pages_read_while_transcribing_are_left_to_job_recovery(
    session: Session, repository: PageRepository
) -> None:
    page = prepared_job(session=session, job_state=JobState.TRANSCRIBING)
    interrupt_page_retry(repository=repository, page=page)

    page_recovery = repository.recover_interrupted_page_retries()

    assert page_recovery.requeued_pages == ()
    assert only_page(repository=repository, job_id=page.job_id).status is PageStatus.READING


def test_queued_retries_that_did_not_start_are_left_alone(
    session: Session, repository: PageRepository
) -> None:
    page = prepared_job(session=session, job_state=JobState.RETRYING_PAGE)
    repository.set_page_status(page=page, status=PageStatus.RETRY_QUEUED)

    page_recovery = repository.recover_interrupted_page_retries()

    assert page_recovery.requeued_pages == ()
    assert only_page(repository=repository, job_id=page.job_id).retry_recovery_count == 0


def test_prepared_pages_start_without_retry_recoveries(
    session: Session, repository: PageRepository
) -> None:
    page = prepared_job(session=session, job_state=JobState.TRANSCRIBING)

    assert only_page(repository=repository, job_id=page.job_id).retry_recovery_count == 0

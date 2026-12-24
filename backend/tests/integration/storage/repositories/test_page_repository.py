import pytest
from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    JobId,
    JobPageNotFoundError,
    PageFailureReason,
    PageStatus,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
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

FIRST_IMAGE_SHA256 = "1" * 64
SECOND_IMAGE_SHA256 = "2" * 64


NEW_JOB = NewJob(upload_file_name="etude.pdf", pdf_sha256="a" * 64)


@pytest.fixture
def job_id(session: Session) -> JobId:
    job = JobRepository(session=session).create_job(NEW_JOB)
    return job.id


@pytest.fixture
def repository(session: Session) -> PageRepository:
    return PageRepository(session=session)


def test_prepared_page_starts_pending(repository: PageRepository, job_id: JobId) -> None:
    page = PageKey(job_id=job_id, page_number=1)
    prepared_page = PreparedPage(page=page, image_sha256=FIRST_IMAGE_SHA256)

    saved_page = repository.save_prepared_page(prepared_page)

    assert saved_page.status is PageStatus.PENDING
    assert saved_page.image_sha256 == FIRST_IMAGE_SHA256


def test_preparing_a_page_again_replaces_it_and_resets_it_to_pending(
    repository: PageRepository, job_id: JobId
) -> None:
    page = PageKey(job_id=job_id, page_number=1)
    repository.save_prepared_page(PreparedPage(page=page, image_sha256=FIRST_IMAGE_SHA256))
    repository.mark_page_failed(page=page, failure_reason=PageFailureReason.REFUSED)

    repository.save_prepared_page(PreparedPage(page=page, image_sha256=SECOND_IMAGE_SHA256))

    pages = repository.list_pages(job_id)
    assert len(pages) == 1
    assert pages[0].status is PageStatus.PENDING
    assert pages[0].failure_reason is None
    assert pages[0].image_sha256 == SECOND_IMAGE_SHA256


def test_pages_are_listed_in_page_order(repository: PageRepository, job_id: JobId) -> None:
    second_page = PageKey(job_id=job_id, page_number=2)
    first_page = PageKey(job_id=job_id, page_number=1)
    repository.save_prepared_page(PreparedPage(page=second_page, image_sha256=SECOND_IMAGE_SHA256))
    repository.save_prepared_page(PreparedPage(page=first_page, image_sha256=FIRST_IMAGE_SHA256))

    page_numbers = [page.page_number for page in repository.list_pages(job_id)]

    assert page_numbers == [1, 2]


def test_set_page_status_changes_the_status(repository: PageRepository, job_id: JobId) -> None:
    page = PageKey(job_id=job_id, page_number=1)
    repository.save_prepared_page(PreparedPage(page=page, image_sha256=FIRST_IMAGE_SHA256))

    changed_page = repository.set_page_status(page=page, status=PageStatus.READING)

    assert changed_page.status is PageStatus.READING


def test_set_page_status_refuses_failed_without_reason(
    repository: PageRepository, job_id: JobId
) -> None:
    page = PageKey(job_id=job_id, page_number=1)
    repository.save_prepared_page(PreparedPage(page=page, image_sha256=FIRST_IMAGE_SHA256))

    with pytest.raises(ValueError, match="mark_page_failed"):
        repository.set_page_status(page=page, status=PageStatus.FAILED)


def test_queueing_a_failed_page_for_retry_clears_its_reason(
    repository: PageRepository, job_id: JobId
) -> None:
    page = PageKey(job_id=job_id, page_number=1)
    repository.save_prepared_page(PreparedPage(page=page, image_sha256=FIRST_IMAGE_SHA256))
    repository.mark_page_failed(page=page, failure_reason=PageFailureReason.BUDGET_EXCEEDED)

    queued_page = repository.set_page_status(page=page, status=PageStatus.RETRY_QUEUED)

    assert queued_page.status is PageStatus.RETRY_QUEUED
    assert queued_page.failure_reason is None


def test_mark_page_failed_keeps_the_reason(repository: PageRepository, job_id: JobId) -> None:
    page = PageKey(job_id=job_id, page_number=1)
    repository.save_prepared_page(PreparedPage(page=page, image_sha256=FIRST_IMAGE_SHA256))

    failed_page = repository.mark_page_failed(
        page=page, failure_reason=PageFailureReason.INVALID_OUTPUT
    )

    assert failed_page.status is PageStatus.FAILED
    assert failed_page.failure_reason is PageFailureReason.INVALID_OUTPUT


def test_unknown_page_raises_not_found(repository: PageRepository, job_id: JobId) -> None:
    missing_page = PageKey(job_id=job_id, page_number=7)

    with pytest.raises(JobPageNotFoundError):
        repository.set_page_status(page=missing_page, status=PageStatus.READING)


def test_pages_of_other_jobs_are_not_listed(
    repository: PageRepository, job_id: JobId, session: Session
) -> None:
    other_job = JobRepository(session=session).create_job(NEW_JOB)
    other_job_page = PageKey(job_id=other_job.id, page_number=1)
    repository.save_prepared_page(
        PreparedPage(page=other_job_page, image_sha256=FIRST_IMAGE_SHA256)
    )

    pages = repository.list_pages(job_id)

    assert pages == []


def test_page_key_rejects_page_number_zero(job_id: JobId) -> None:
    with pytest.raises(InvalidDomainValueError):
        PageKey(job_id=job_id, page_number=0)


def test_mark_page_failed_raises_not_found_for_unknown_page(
    repository: PageRepository, job_id: JobId
) -> None:
    missing_page = PageKey(job_id=job_id, page_number=7)

    with pytest.raises(JobPageNotFoundError):
        repository.mark_page_failed(page=missing_page, failure_reason=PageFailureReason.REFUSED)

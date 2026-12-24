from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    JobFailureReason,
    JobId,
    JobNotFoundError,
    JobState,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.storage.repositories.job_repository import (
    JobRepository,
    NewJob,
)

START_TIME = datetime(2026, 12, 20, 17, 0, tzinfo=UTC)
UNKNOWN_JOB_ID = JobId(UUID("00000000-0000-4000-8000-000000000099"))
NEW_JOB = NewJob(upload_file_name="etude.pdf", pdf_sha256="a" * 64)


class SteppingClock:
    """A clock that moves one minute forward on every reading."""

    def __init__(self) -> None:
        self.readings = 0

    def __call__(self) -> datetime:
        reading = START_TIME + timedelta(minutes=self.readings)
        self.readings += 1
        return reading


@pytest.fixture
def repository(session: Session) -> JobRepository:
    return JobRepository(session=session, clock=SteppingClock())


def test_new_job_starts_uploaded_without_pages_or_tokens(repository: JobRepository) -> None:
    job = repository.create_job(NEW_JOB)

    assert job.state is JobState.UPLOADED
    assert job.page_count is None
    assert job.tokens_used == 0
    assert job.created_at == START_TIME


def test_created_job_can_be_read_back_after_commit(
    repository: JobRepository, session: Session
) -> None:
    created_job = repository.create_job(NEW_JOB)
    session.commit()
    session.expire_all()

    loaded_job = repository.get_job(created_job.id)

    assert loaded_job == created_job


def test_get_job_raises_not_found_for_unknown_id(repository: JobRepository) -> None:
    with pytest.raises(JobNotFoundError):
        repository.get_job(UNKNOWN_JOB_ID)


def test_jobs_are_listed_newest_first(repository: JobRepository) -> None:
    older_job = repository.create_job(NEW_JOB)
    newer_job = repository.create_job(NEW_JOB)

    listed_ids = [job.id for job in repository.list_jobs_newest_first()]

    assert listed_ids == [newer_job.id, older_job.id]


def test_set_job_state_changes_state_and_updated_time(repository: JobRepository) -> None:
    job = repository.create_job(NEW_JOB)

    changed_job = repository.set_job_state(job_id=job.id, state=JobState.PREPARING)

    assert changed_job.state is JobState.PREPARING
    assert changed_job.updated_at > job.updated_at


def test_set_job_state_refuses_failed_without_reason(repository: JobRepository) -> None:
    job = repository.create_job(NEW_JOB)

    with pytest.raises(ValueError, match="mark_job_failed"):
        repository.set_job_state(job_id=job.id, state=JobState.FAILED)


def test_mark_job_failed_keeps_the_reason(repository: JobRepository) -> None:
    job = repository.create_job(NEW_JOB)

    failed_job = repository.mark_job_failed(
        job_id=job.id, failure_reason=JobFailureReason.ALL_PAGES_FAILED
    )

    assert failed_job.state is JobState.FAILED
    assert failed_job.failure_reason is JobFailureReason.ALL_PAGES_FAILED


def test_set_page_count_stores_the_count(repository: JobRepository) -> None:
    job = repository.create_job(NEW_JOB)

    changed_job = repository.set_page_count(job_id=job.id, page_count=3)

    assert changed_job.page_count == 3


def test_tokens_used_add_up_over_attempts(repository: JobRepository) -> None:
    job = repository.create_job(NEW_JOB)
    repository.add_tokens_used(job_id=job.id, tokens=1200)

    changed_job = repository.add_tokens_used(job_id=job.id, tokens=800)

    assert changed_job.tokens_used == 2000


def test_tokens_added_in_another_session_are_not_lost(
    repository: JobRepository, session: Session
) -> None:
    job = repository.create_job(NEW_JOB)
    session.commit()
    other_session = Session(bind=session.get_bind())
    JobRepository(session=other_session).add_tokens_used(job_id=job.id, tokens=500)
    other_session.commit()
    other_session.close()

    changed_job = repository.add_tokens_used(job_id=job.id, tokens=300)

    assert changed_job.tokens_used == 800


def test_add_tokens_used_raises_not_found_for_unknown_id(repository: JobRepository) -> None:
    with pytest.raises(JobNotFoundError):
        repository.add_tokens_used(job_id=UNKNOWN_JOB_ID, tokens=10)


def test_failed_job_cannot_move_to_another_state(repository: JobRepository) -> None:
    job = repository.create_job(NEW_JOB)
    repository.mark_job_failed(job_id=job.id, failure_reason=JobFailureReason.PDF_UNREADABLE)

    with pytest.raises(ValueError, match="has failed"):
        repository.set_job_state(job_id=job.id, state=JobState.UPLOADED)


def test_set_page_count_rejects_zero_before_writing(repository: JobRepository) -> None:
    job = repository.create_job(NEW_JOB)

    with pytest.raises(InvalidDomainValueError):
        repository.set_page_count(job_id=job.id, page_count=0)


def test_mark_job_failed_raises_not_found_for_unknown_id(repository: JobRepository) -> None:
    with pytest.raises(JobNotFoundError):
        repository.mark_job_failed(
            job_id=UNKNOWN_JOB_ID, failure_reason=JobFailureReason.INTERNAL_ERROR
        )


def test_failed_job_keeps_its_first_reason(repository: JobRepository) -> None:
    job = repository.create_job(NEW_JOB)
    repository.mark_job_failed(job_id=job.id, failure_reason=JobFailureReason.PDF_UNREADABLE)

    with pytest.raises(ValueError, match="has failed"):
        repository.mark_job_failed(job_id=job.id, failure_reason=JobFailureReason.INTERNAL_ERROR)

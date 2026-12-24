from datetime import UTC, datetime
from uuid import UUID

import pytest
from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    JobId,
    JobNotFoundError,
    JobState,
    JobStateConflictError,
)
from app.storage.repositories.job_repository import (
    JobRepository,
    NewJob,
)

NEW_JOB = NewJob(upload_file_name="etude.pdf", pdf_sha256="a" * 64)
MOVED_AT = datetime(2026, 12, 21, 3, 0, tzinfo=UTC)
UNKNOWN_JOB_ID = JobId(UUID("00000000-0000-4000-8000-000000000099"))


def fixed_clock() -> datetime:
    return MOVED_AT


@pytest.fixture
def repository(session: Session) -> JobRepository:
    return JobRepository(session=session, clock=fixed_clock)


@pytest.fixture
def job_id_in_review(repository: JobRepository) -> JobId:
    job = repository.create_job(NEW_JOB)
    repository.set_job_state(job_id=job.id, state=JobState.READY_FOR_REVIEW)
    return job.id


def test_job_in_the_expected_state_moves_to_the_new_one(
    repository: JobRepository, job_id_in_review: JobId
) -> None:
    job = repository.move_job_from_state(
        job_id=job_id_in_review, from_state=JobState.READY_FOR_REVIEW, to_state=JobState.REVIEWED
    )

    assert job.state is JobState.REVIEWED
    assert repository.get_job(job_id_in_review).state is JobState.REVIEWED


def test_moving_to_the_same_state_updates_the_change_time(
    repository: JobRepository, job_id_in_review: JobId
) -> None:
    job = repository.move_job_from_state(
        job_id=job_id_in_review,
        from_state=JobState.READY_FOR_REVIEW,
        to_state=JobState.READY_FOR_REVIEW,
    )

    assert job.updated_at == MOVED_AT


def test_job_in_another_state_is_a_job_state_conflict(
    repository: JobRepository, job_id_in_review: JobId
) -> None:
    repository.set_job_state(job_id=job_id_in_review, state=JobState.RETRYING_PAGE)

    with pytest.raises(JobStateConflictError, match="retrying_page"):
        repository.move_job_from_state(
            job_id=job_id_in_review,
            from_state=JobState.READY_FOR_REVIEW,
            to_state=JobState.REVIEWED,
        )


def test_moving_an_unknown_job_is_not_found(repository: JobRepository) -> None:
    with pytest.raises(JobNotFoundError):
        repository.move_job_from_state(
            job_id=UNKNOWN_JOB_ID, from_state=JobState.READY_FOR_REVIEW, to_state=JobState.REVIEWED
        )


def test_moving_to_failed_is_refused_because_it_needs_a_reason(
    repository: JobRepository, job_id_in_review: JobId
) -> None:
    with pytest.raises(ValueError, match="mark_job_failed"):
        repository.move_job_from_state(
            job_id=job_id_in_review, from_state=JobState.READY_FOR_REVIEW, to_state=JobState.FAILED
        )

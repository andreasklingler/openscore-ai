from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    JobState,
)
from app.storage.repositories.job_repository import (
    JobRepository,
    NewJob,
)

START_TIME = datetime(2026, 12, 20, 17, 0, tzinfo=UTC)
NEW_JOB = NewJob(upload_file_name="etude.pdf", pdf_sha256="a" * 64)
ONLY_PREPARING = frozenset({JobState.PREPARING})


class SteppingClock:
    """A clock that moves one minute forward on every reading."""

    def __init__(self) -> None:
        self.readings = 0

    def __call__(self) -> datetime:
        reading = START_TIME + timedelta(minutes=self.readings)
        self.readings += 1
        return reading


def test_claim_moves_the_oldest_uploaded_job_to_preparing(session: Session) -> None:
    repository = JobRepository(session=session, clock=SteppingClock())
    older_job = repository.create_job(NEW_JOB)
    repository.create_job(NEW_JOB)

    claimed_job = repository.claim_oldest_uploaded_job()

    assert claimed_job is not None
    assert claimed_job.id == older_job.id
    assert claimed_job.state is JobState.PREPARING
    assert repository.get_job(older_job.id).state is JobState.PREPARING


def test_claim_returns_none_when_no_job_is_uploaded(session: Session) -> None:
    repository = JobRepository(session=session)

    assert repository.claim_oldest_uploaded_job() is None


def test_a_claimed_job_is_not_claimed_again(session: Session) -> None:
    repository = JobRepository(session=session)
    repository.create_job(NEW_JOB)
    repository.claim_oldest_uploaded_job()

    assert repository.claim_oldest_uploaded_job() is None


def test_claim_skips_jobs_in_other_states(session: Session) -> None:
    repository = JobRepository(session=session, clock=SteppingClock())
    transcribing_job = repository.create_job(NEW_JOB)
    repository.set_job_state(job_id=transcribing_job.id, state=JobState.TRANSCRIBING)
    uploaded_job = repository.create_job(NEW_JOB)

    claimed_job = repository.claim_oldest_uploaded_job()

    assert claimed_job is not None
    assert claimed_job.id == uploaded_job.id


def test_preparing_jobs_return_to_uploaded(session: Session) -> None:
    repository = JobRepository(session=session)
    job = repository.create_job(NEW_JOB)
    repository.claim_oldest_uploaded_job()

    job_recovery = repository.recover_interrupted_jobs(interrupted_states=ONLY_PREPARING)

    assert [restarted_job.id for restarted_job in job_recovery.restarted_jobs] == [job.id]
    assert repository.get_job(job.id).state is JobState.UPLOADED


def test_returning_preparing_jobs_leaves_other_states_alone(session: Session) -> None:
    repository = JobRepository(session=session)
    job = repository.create_job(NEW_JOB)
    repository.set_job_state(job_id=job.id, state=JobState.TRANSCRIBING)

    job_recovery = repository.recover_interrupted_jobs(interrupted_states=ONLY_PREPARING)

    assert job_recovery.restarted_jobs == ()
    assert repository.get_job(job.id).state is JobState.TRANSCRIBING

import pytest
from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    MAXIMUM_JOB_RECOVERIES,
    Job,
    JobFailureReason,
    JobState,
)
from app.storage.repositories.job_repository import (
    JobRepository,
    NewJob,
)

NEW_JOB = NewJob(upload_file_name="etude.pdf", pdf_sha256="a" * 64)
ONLY_PREPARING = frozenset({JobState.PREPARING})
PREPARING_AND_TRANSCRIBING = frozenset({JobState.PREPARING, JobState.TRANSCRIBING})


@pytest.fixture
def repository(session: Session) -> JobRepository:
    return JobRepository(session=session)


def interrupt_while_preparing(*, repository: JobRepository, job: Job) -> None:
    """Put the job in `preparing`, as a worker crash would leave it."""
    repository.set_job_state(job_id=job.id, state=JobState.PREPARING)


def test_each_recovery_raises_the_recovery_count(repository: JobRepository) -> None:
    job = repository.create_job(NEW_JOB)

    for _ in range(MAXIMUM_JOB_RECOVERIES):
        interrupt_while_preparing(repository=repository, job=job)
        repository.recover_interrupted_jobs(interrupted_states=ONLY_PREPARING)

    recovered_job = repository.get_job(job.id)
    assert recovered_job.state is JobState.UPLOADED
    assert recovered_job.recovery_count == MAXIMUM_JOB_RECOVERIES


def test_restarted_jobs_carry_their_new_recovery_count(repository: JobRepository) -> None:
    job = repository.create_job(NEW_JOB)
    interrupt_while_preparing(repository=repository, job=job)

    job_recovery = repository.recover_interrupted_jobs(interrupted_states=ONLY_PREPARING)

    assert [restarted.recovery_count for restarted in job_recovery.restarted_jobs] == [1]
    assert job_recovery.failed_jobs == ()


def test_a_job_that_would_be_recovered_a_third_time_fails_with_internal_error(
    repository: JobRepository,
) -> None:
    job = repository.create_job(NEW_JOB)
    for _ in range(MAXIMUM_JOB_RECOVERIES):
        interrupt_while_preparing(repository=repository, job=job)
        repository.recover_interrupted_jobs(interrupted_states=ONLY_PREPARING)
    interrupt_while_preparing(repository=repository, job=job)

    job_recovery = repository.recover_interrupted_jobs(interrupted_states=ONLY_PREPARING)

    failed_job = repository.get_job(job.id)
    assert failed_job.state is JobState.FAILED
    assert failed_job.failure_reason is JobFailureReason.INTERNAL_ERROR
    assert failed_job.recovery_count == MAXIMUM_JOB_RECOVERIES
    assert [failed.id for failed in job_recovery.failed_jobs] == [job.id]
    assert job_recovery.restarted_jobs == ()


def test_transcribing_jobs_are_recovered_when_asked(repository: JobRepository) -> None:
    job = repository.create_job(NEW_JOB)
    repository.set_job_state(job_id=job.id, state=JobState.TRANSCRIBING)

    repository.recover_interrupted_jobs(interrupted_states=PREPARING_AND_TRANSCRIBING)

    recovered_job = repository.get_job(job.id)
    assert recovered_job.state is JobState.UPLOADED
    assert recovered_job.recovery_count == 1


def test_recovery_leaves_jobs_that_are_not_running_alone(repository: JobRepository) -> None:
    uploaded_job = repository.create_job(NEW_JOB)
    reviewed_job = repository.create_job(NEW_JOB)
    repository.set_job_state(job_id=reviewed_job.id, state=JobState.READY_FOR_REVIEW)

    job_recovery = repository.recover_interrupted_jobs(
        interrupted_states=PREPARING_AND_TRANSCRIBING
    )

    assert job_recovery.restarted_jobs == ()
    assert repository.get_job(uploaded_job.id).recovery_count == 0
    assert repository.get_job(reviewed_job.id).state is JobState.READY_FOR_REVIEW


def test_recovery_refuses_states_a_worker_does_not_run_jobs_in(
    repository: JobRepository,
) -> None:
    states_with_a_finished_one = frozenset({JobState.PREPARING, JobState.READY_FOR_REVIEW})

    with pytest.raises(ValueError, match="ready_for_review"):
        repository.recover_interrupted_jobs(interrupted_states=states_with_a_finished_one)


def test_new_jobs_start_without_recoveries(repository: JobRepository) -> None:
    job = repository.create_job(NEW_JOB)

    assert job.recovery_count == 0

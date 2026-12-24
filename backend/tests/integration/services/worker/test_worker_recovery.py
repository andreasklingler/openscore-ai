import asyncio
from collections.abc import Iterator

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.job import (
    MAXIMUM_JOB_RECOVERIES,
    MAXIMUM_PAGE_RETRY_RECOVERIES,
    Job,
    JobFailureReason,
    JobId,
    JobPage,
    JobState,
    PageFailureReason,
    PageStatus,
)
from app.services.worker.worker import (
    JobWorker,
    WorkerDependencies,
)
from app.storage.engine.database import (
    create_database_engine,
    create_session_factory,
)
from app.storage.engine.file_store import (
    FileStore,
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
from tests.support.scripted_llm_client import ScriptedLlmClient

# The file name stands in for sheet contents, which must never reach the log.
PRIVATE_FILE_NAME = "private-etude.pdf"
NEW_JOB = NewJob(upload_file_name=PRIVATE_FILE_NAME, pdf_sha256="a" * 64)
IMAGE_SHA256 = "1" * 64


@pytest.fixture
def session_factory(app_settings: AppSettings) -> Iterator[sessionmaker[Session]]:
    engine = create_database_engine(app_settings.database_url)
    yield create_session_factory(engine)
    engine.dispose()


@pytest.fixture
def worker(
    app_settings: AppSettings,
    session_factory: sessionmaker[Session],
    event_loop_runner: asyncio.Runner,
) -> JobWorker:
    dependencies = WorkerDependencies(
        session_factory=session_factory,
        file_store=FileStore(data_directory=app_settings.data_directory),
        settings=app_settings,
        llm_client=ScriptedLlmClient(),
        event_loop_runner=event_loop_runner,
    )
    return JobWorker(dependencies=dependencies)


def job_in_state(*, session_factory: sessionmaker[Session], state: JobState) -> Job:
    with session_factory() as session:
        repository = JobRepository(session=session)
        job = repository.create_job(NEW_JOB)
        job = repository.set_job_state(job_id=job.id, state=state)
        session.commit()
    return job


def interrupt_while_preparing(*, session_factory: sessionmaker[Session], job: Job) -> None:
    with session_factory() as session:
        JobRepository(session=session).set_job_state(job_id=job.id, state=JobState.PREPARING)
        session.commit()


def job_with_a_page_retry(*, session_factory: sessionmaker[Session]) -> PageKey:
    """A job in `retrying_page` whose only page is queued for a retry; return that page."""
    job = job_in_state(session_factory=session_factory, state=JobState.RETRYING_PAGE)
    page = PageKey(job_id=job.id, page_number=1)
    with session_factory() as session:
        page_repository = PageRepository(session=session)
        page_repository.save_prepared_page(PreparedPage(page=page, image_sha256=IMAGE_SHA256))
        page_repository.set_page_status(page=page, status=PageStatus.RETRY_QUEUED)
        session.commit()
    return page


def interrupt_page_retry(*, session_factory: sessionmaker[Session], page: PageKey) -> None:
    with session_factory() as session:
        PageRepository(session=session).set_page_status(page=page, status=PageStatus.READING)
        session.commit()


def reload_job(*, session_factory: sessionmaker[Session], job_id: JobId) -> Job:
    with session_factory() as session:
        return JobRepository(session=session).get_job(job_id)


def reload_page(*, session_factory: sessionmaker[Session], page: PageKey) -> JobPage:
    with session_factory() as session:
        pages = PageRepository(session=session).list_pages(page.job_id)
    return pages[page.page_number - 1]


def test_an_interrupted_job_is_restarted_and_its_recovery_counted(
    worker: JobWorker, session_factory: sessionmaker[Session], caplog: pytest.LogCaptureFixture
) -> None:
    job = job_in_state(session_factory=session_factory, state=JobState.PREPARING)

    worker.recover_interrupted_jobs()

    recovered_job = reload_job(session_factory=session_factory, job_id=job.id)
    assert recovered_job.state is JobState.UPLOADED
    assert recovered_job.recovery_count == 1
    assert f"Job {job.id} was interrupted; it runs again (recovery 1)" in caplog.text
    assert PRIVATE_FILE_NAME not in caplog.text


def test_a_job_interrupted_a_third_time_fails_with_internal_error(
    worker: JobWorker, session_factory: sessionmaker[Session], caplog: pytest.LogCaptureFixture
) -> None:
    job = job_in_state(session_factory=session_factory, state=JobState.PREPARING)
    for _ in range(MAXIMUM_JOB_RECOVERIES):
        worker.recover_interrupted_jobs()
        interrupt_while_preparing(session_factory=session_factory, job=job)

    worker.recover_interrupted_jobs()

    failed_job = reload_job(session_factory=session_factory, job_id=job.id)
    assert failed_job.state is JobState.FAILED
    assert failed_job.failure_reason is JobFailureReason.INTERNAL_ERROR
    assert f"Job {job.id} failed: interrupted again after 2 recoveries" in caplog.text
    assert PRIVATE_FILE_NAME not in caplog.text


def test_an_interrupted_transcribing_job_is_restarted_and_its_recovery_counted(
    worker: JobWorker, session_factory: sessionmaker[Session]
) -> None:
    job = job_in_state(session_factory=session_factory, state=JobState.TRANSCRIBING)

    worker.recover_interrupted_jobs()

    recovered_job = reload_job(session_factory=session_factory, job_id=job.id)
    assert recovered_job.state is JobState.UPLOADED
    assert recovered_job.recovery_count == 1


def test_an_interrupted_page_retry_is_queued_again(
    worker: JobWorker, session_factory: sessionmaker[Session], caplog: pytest.LogCaptureFixture
) -> None:
    page = job_with_a_page_retry(session_factory=session_factory)
    interrupt_page_retry(session_factory=session_factory, page=page)

    worker.recover_interrupted_jobs()

    requeued_page = reload_page(session_factory=session_factory, page=page)
    assert requeued_page.status is PageStatus.RETRY_QUEUED
    assert requeued_page.retry_recovery_count == 1
    job = reload_job(session_factory=session_factory, job_id=page.job_id)
    assert job.state is JobState.RETRYING_PAGE
    assert f"Job {page.job_id} page 1 retry was interrupted" in caplog.text
    assert PRIVATE_FILE_NAME not in caplog.text


def test_a_page_retry_interrupted_a_third_time_fails_and_the_job_returns_to_review(
    worker: JobWorker, session_factory: sessionmaker[Session], caplog: pytest.LogCaptureFixture
) -> None:
    page = job_with_a_page_retry(session_factory=session_factory)
    for _ in range(MAXIMUM_PAGE_RETRY_RECOVERIES):
        interrupt_page_retry(session_factory=session_factory, page=page)
        worker.recover_interrupted_jobs()
    interrupt_page_retry(session_factory=session_factory, page=page)

    worker.recover_interrupted_jobs()

    failed_page = reload_page(session_factory=session_factory, page=page)
    assert failed_page.status is PageStatus.FAILED
    assert failed_page.failure_reason is PageFailureReason.WORKER_CRASHED
    job = reload_job(session_factory=session_factory, job_id=page.job_id)
    assert job.state is JobState.READY_FOR_REVIEW
    assert f"Job {page.job_id} page 1 retry failed" in caplog.text
    assert PRIVATE_FILE_NAME not in caplog.text

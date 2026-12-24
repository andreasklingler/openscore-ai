import asyncio
import threading
from collections.abc import Iterator
from dataclasses import replace
from typing import override

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.content_hash import (
    ContentHash,
)
from app.domain.jobs.job import (
    Job,
    JobFailureReason,
    JobState,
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
    PageRepository,
)
from tests.support.sample_pdfs import pdf_with_an_oversized_page, pdf_with_ink_pages
from tests.support.scripted_llm_client import ScriptedLlmClient

MISSING_PDF_SHA256 = "c" * 64
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@pytest.fixture
def session_factory(app_settings: AppSettings) -> Iterator[sessionmaker[Session]]:
    engine = create_database_engine(app_settings.database_url)
    yield create_session_factory(engine)
    engine.dispose()


@pytest.fixture
def file_store(app_settings: AppSettings) -> FileStore:
    return FileStore(data_directory=app_settings.data_directory)


@pytest.fixture
def llm_client() -> ScriptedLlmClient:
    # Answers every call with a valid page holding one measure.
    return ScriptedLlmClient()


@pytest.fixture
def worker_dependencies(
    app_settings: AppSettings,
    session_factory: sessionmaker[Session],
    event_loop_runner: asyncio.Runner,
) -> WorkerDependencies:
    return WorkerDependencies(
        session_factory=session_factory,
        file_store=FileStore(data_directory=app_settings.data_directory),
        settings=app_settings,
        llm_client=ScriptedLlmClient(),
        event_loop_runner=event_loop_runner,
    )


@pytest.fixture
def worker(worker_dependencies: WorkerDependencies, llm_client: ScriptedLlmClient) -> JobWorker:
    dependencies = replace(worker_dependencies, llm_client=llm_client)
    return JobWorker(dependencies=dependencies)


def upload_job(
    *, session_factory: sessionmaker[Session], file_store: FileStore, pdf_bytes: bytes
) -> Job:
    pdf_hash = file_store.save_pdf(pdf_bytes=pdf_bytes)
    new_job = NewJob(upload_file_name="etude.pdf", pdf_sha256=pdf_hash.sha256_hex)
    return create_job(session_factory=session_factory, new_job=new_job)


def create_job(*, session_factory: sessionmaker[Session], new_job: NewJob) -> Job:
    with session_factory() as session:
        job = JobRepository(session=session).create_job(new_job)
        session.commit()
    return job


def reload_job(*, session_factory: sessionmaker[Session], job: Job) -> Job:
    with session_factory() as session:
        return JobRepository(session=session).get_job(job.id)


def test_run_next_job_prepares_and_reads_every_page_and_moves_on_to_review(
    worker: JobWorker, session_factory: sessionmaker[Session], file_store: FileStore
) -> None:
    pdf_bytes = pdf_with_ink_pages(page_count=2)
    job = upload_job(session_factory=session_factory, file_store=file_store, pdf_bytes=pdf_bytes)

    has_run_a_job = worker.run_next_job()

    assert has_run_a_job
    read_job = reload_job(session_factory=session_factory, job=job)
    assert read_job.state is JobState.READY_FOR_REVIEW
    assert read_job.page_count == 2
    with session_factory() as session:
        pages = PageRepository(session=session).list_pages(job.id)
    assert [page.page_number for page in pages] == [1, 2]
    assert [page.status for page in pages] == [PageStatus.OK, PageStatus.OK]


def test_prepared_page_images_are_in_the_file_store(
    worker: JobWorker, session_factory: sessionmaker[Session], file_store: FileStore
) -> None:
    pdf_bytes = pdf_with_ink_pages(page_count=1)
    job = upload_job(session_factory=session_factory, file_store=file_store, pdf_bytes=pdf_bytes)

    worker.run_next_job()

    with session_factory() as session:
        page = PageRepository(session=session).list_pages(job.id)[0]
    image_hash = ContentHash(sha256_hex=page.image_sha256)
    assert file_store.load_page_image(image_hash=image_hash).startswith(PNG_SIGNATURE)


def test_run_next_job_reports_when_there_is_nothing_to_run(worker: JobWorker) -> None:
    assert not worker.run_next_job()


def test_an_unreadable_pdf_fails_the_job_with_pdf_unreadable(
    worker: JobWorker, session_factory: sessionmaker[Session], file_store: FileStore
) -> None:
    job = upload_job(session_factory=session_factory, file_store=file_store, pdf_bytes=b"no pdf")

    worker.run_next_job()

    failed_job = reload_job(session_factory=session_factory, job=job)
    assert failed_job.state is JobState.FAILED
    assert failed_job.failure_reason is JobFailureReason.PDF_UNREADABLE


class BrokenFileStore(FileStore):
    """A file store whose PDFs cannot be read, failing with an error that is not ours."""

    @override
    def load_pdf(self, *, pdf_hash: ContentHash) -> bytes:
        message = "disk on fire, sheet title: secret"
        raise RuntimeError(message)


def test_an_unexpected_error_fails_the_job_with_internal_error(
    worker_dependencies: WorkerDependencies,
    session_factory: sessionmaker[Session],
    caplog: pytest.LogCaptureFixture,
) -> None:
    broken_file_store = BrokenFileStore(data_directory=worker_dependencies.settings.data_directory)
    dependencies = replace(worker_dependencies, file_store=broken_file_store)
    new_job = NewJob(upload_file_name="etude.pdf", pdf_sha256=MISSING_PDF_SHA256)
    job = create_job(session_factory=session_factory, new_job=new_job)

    JobWorker(dependencies=dependencies).run_next_job()

    failed_job = reload_job(session_factory=session_factory, job=job)
    assert failed_job.failure_reason is JobFailureReason.INTERNAL_ERROR
    assert "RuntimeError" in caplog.text
    assert "secret" not in caplog.text


def test_a_missing_stored_pdf_fails_the_job_with_internal_error(
    worker: JobWorker, session_factory: sessionmaker[Session], caplog: pytest.LogCaptureFixture
) -> None:
    # The PDF was never stored: a broken volume, not the user's fault.
    new_job = NewJob(upload_file_name="etude.pdf", pdf_sha256=MISSING_PDF_SHA256)
    job = create_job(session_factory=session_factory, new_job=new_job)

    worker.run_next_job()

    failed_job = reload_job(session_factory=session_factory, job=job)
    assert failed_job.failure_reason is JobFailureReason.INTERNAL_ERROR
    assert "StoredFileMissingError" in caplog.text
    assert "missing" not in caplog.text


def test_a_page_too_large_to_render_fails_the_job_with_pdf_unreadable(
    worker: JobWorker, session_factory: sessionmaker[Session], file_store: FileStore
) -> None:
    pdf_bytes = pdf_with_an_oversized_page()
    job = upload_job(session_factory=session_factory, file_store=file_store, pdf_bytes=pdf_bytes)

    worker.run_next_job()

    failed_job = reload_job(session_factory=session_factory, job=job)
    assert failed_job.failure_reason is JobFailureReason.PDF_UNREADABLE


def test_recovery_returns_an_interrupted_job_that_then_runs_again(
    worker: JobWorker, session_factory: sessionmaker[Session], file_store: FileStore
) -> None:
    pdf_bytes = pdf_with_ink_pages(page_count=1)
    job = upload_job(session_factory=session_factory, file_store=file_store, pdf_bytes=pdf_bytes)
    with session_factory() as session:
        JobRepository(session=session).claim_oldest_uploaded_job()
        session.commit()

    worker.recover_interrupted_jobs()
    worker.run_next_job()

    assert reload_job(session_factory=session_factory, job=job).state is JobState.READY_FOR_REVIEW


def test_preparing_again_keeps_one_row_per_page(
    worker: JobWorker, session_factory: sessionmaker[Session], file_store: FileStore
) -> None:
    pdf_bytes = pdf_with_ink_pages(page_count=2)
    job = upload_job(session_factory=session_factory, file_store=file_store, pdf_bytes=pdf_bytes)
    worker.run_next_job()
    with session_factory() as session:
        JobRepository(session=session).set_job_state(job_id=job.id, state=JobState.UPLOADED)
        session.commit()

    worker.run_next_job()

    with session_factory() as session:
        pages = PageRepository(session=session).list_pages(job.id)
    assert [page.page_number for page in pages] == [1, 2]


class StopWhenIdleEvent(threading.Event):
    """A stop event that stops the worker the first time it waits, that is when it is idle."""

    @override
    def wait(self, timeout: float | None = None) -> bool:
        self.set()
        return True


def test_run_until_stopped_runs_waiting_jobs_until_idle_and_stopped(
    worker: JobWorker, session_factory: sessionmaker[Session], file_store: FileStore
) -> None:
    pdf_bytes = pdf_with_ink_pages(page_count=1)
    job = upload_job(session_factory=session_factory, file_store=file_store, pdf_bytes=pdf_bytes)

    worker.run_until_stopped(stop_event=StopWhenIdleEvent())

    assert reload_job(session_factory=session_factory, job=job).state is JobState.READY_FOR_REVIEW


def test_run_until_stopped_runs_nothing_once_stopped(
    worker: JobWorker, session_factory: sessionmaker[Session], file_store: FileStore
) -> None:
    pdf_bytes = pdf_with_ink_pages(page_count=1)
    job = upload_job(session_factory=session_factory, file_store=file_store, pdf_bytes=pdf_bytes)
    stop_event = threading.Event()
    stop_event.set()

    worker.run_until_stopped(stop_event=stop_event)

    assert reload_job(session_factory=session_factory, job=job).state is JobState.UPLOADED

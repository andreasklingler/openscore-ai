import asyncio
from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.job import (
    JobFailureReason,
    JobId,
    JobState,
)
from app.domain.jobs.part_sheet import (
    PartSheet,
    PartSheetKey,
    PartSheetState,
)
from app.llm.calls.errors import (
    LlmRefusalError,
)
from app.services.part_sheets import (
    part_sheet_reading,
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
from app.storage.repositories.part_sheet_repository import (
    NewPartSheet,
    PartSheetRepository,
)
from tests.support.sample_pdfs import pdf_with_ink_pages
from tests.support.scripted_llm_client import (
    SCRIPTED_TOKENS_PER_CALL,
    SCRIPTED_USAGE,
    ScriptedLlmClient,
    empty_page_response,
)


@pytest.fixture
def session_factory(app_settings: AppSettings) -> Iterator[sessionmaker[Session]]:
    engine = create_database_engine(app_settings.database_url)
    yield create_session_factory(engine)
    engine.dispose()


@pytest.fixture
def llm_client() -> ScriptedLlmClient:
    return ScriptedLlmClient()


@dataclass(frozen=True, slots=True, kw_only=True)
class Stored:
    """The database and data directory the worker under test uses."""

    session_factory: sessionmaker[Session]
    app_settings: AppSettings


@pytest.fixture
def stored(session_factory: sessionmaker[Session], app_settings: AppSettings) -> Stored:
    return Stored(session_factory=session_factory, app_settings=app_settings)


@pytest.fixture
def worker(
    stored: Stored, event_loop_runner: asyncio.Runner, llm_client: ScriptedLlmClient
) -> JobWorker:
    dependencies = WorkerDependencies(
        session_factory=stored.session_factory,
        file_store=FileStore(data_directory=stored.app_settings.data_directory),
        settings=stored.app_settings,
        llm_client=llm_client,
        event_loop_runner=event_loop_runner,
    )
    return JobWorker(dependencies=dependencies)


def add_part_sheet(
    *, stored: Stored, pdf_bytes: bytes, job_state: JobState = JobState.READY_FOR_REVIEW
) -> PartSheetKey:
    pdf_hash = FileStore(data_directory=stored.app_settings.data_directory).save_pdf(
        pdf_bytes=pdf_bytes
    )
    with stored.session_factory() as session:
        job = JobRepository(session=session).create_job(
            NewJob(upload_file_name="choir.pdf", pdf_sha256="a" * 64)
        )
        JobRepository(session=session).set_job_state(job_id=job.id, state=job_state)
        new_part_sheet = NewPartSheet(
            job_id=job.id, upload_file_name="soprano.pdf", pdf_sha256=pdf_hash.sha256_hex
        )
        part_sheet = PartSheetRepository(session=session).add_part_sheet(new_part_sheet)
        session.commit()
    return PartSheetKey(job_id=job.id, source_number=part_sheet.source_number)


def load_part_sheet(*, session_factory: sessionmaker[Session], key: PartSheetKey) -> PartSheet:
    with session_factory() as session:
        return PartSheetRepository(session=session).get_part_sheet(key)


def tokens_of_job(*, session_factory: sessionmaker[Session], job_id: JobId) -> int:
    with session_factory() as session:
        return JobRepository(session=session).get_job(job_id).tokens_used


def test_a_part_sheet_is_read_into_a_marked_score(worker: JobWorker, stored: Stored) -> None:
    key = add_part_sheet(
        stored=stored,
        pdf_bytes=pdf_with_ink_pages(page_count=1),
    )

    has_read = worker.run_next_part_sheet()

    assert has_read
    part_sheet = load_part_sheet(session_factory=stored.session_factory, key=key)
    assert (part_sheet.state, part_sheet.page_count) == (PartSheetState.READ, 1)
    with stored.session_factory() as session:
        score = PartSheetRepository(session=session).get_read_score(key)
    assert score is not None
    assert score.parts[0].element_id.startswith("S2-")
    tokens = tokens_of_job(session_factory=stored.session_factory, job_id=key.job_id)
    assert tokens == SCRIPTED_TOKENS_PER_CALL


def test_a_sheet_without_music_fails_and_says_why(
    worker: JobWorker,
    stored: Stored,
    llm_client: ScriptedLlmClient,
) -> None:
    llm_client.then = empty_page_response()
    key = add_part_sheet(
        stored=stored,
        pdf_bytes=pdf_with_ink_pages(page_count=1),
    )

    worker.run_next_part_sheet()

    part_sheet = load_part_sheet(session_factory=stored.session_factory, key=key)
    assert part_sheet.failure_reason is JobFailureReason.NO_MUSIC_FOUND


def test_a_broken_pdf_fails_only_the_sheet(worker: JobWorker, stored: Stored) -> None:
    key = add_part_sheet(stored=stored, pdf_bytes=b"not a pdf")

    worker.run_next_part_sheet()

    part_sheet = load_part_sheet(session_factory=stored.session_factory, key=key)
    assert part_sheet.failure_reason is JobFailureReason.PDF_UNREADABLE


def test_there_is_nothing_to_read_without_a_waiting_sheet(worker: JobWorker) -> None:
    assert not worker.run_next_part_sheet()


def test_an_interrupted_sheet_waits_again_after_a_restart(
    worker: JobWorker, stored: Stored
) -> None:
    key = add_part_sheet(
        stored=stored,
        pdf_bytes=pdf_with_ink_pages(page_count=1),
    )
    with stored.session_factory() as session:
        PartSheetRepository(session=session).claim_oldest_uploaded()
        session.commit()

    worker.recover_interrupted_jobs()

    part_sheet = load_part_sheet(session_factory=stored.session_factory, key=key)
    assert (part_sheet.state, part_sheet.recovery_count) == (PartSheetState.UPLOADED, 1)


def test_a_sheet_that_keeps_crashing_the_worker_fails(worker: JobWorker, stored: Stored) -> None:
    key = add_part_sheet(
        stored=stored,
        pdf_bytes=pdf_with_ink_pages(page_count=1),
    )

    for _crash in range(3):
        with stored.session_factory() as session:
            PartSheetRepository(session=session).claim_oldest_uploaded()
            session.commit()
        worker.recover_interrupted_jobs()

    part_sheet = load_part_sheet(session_factory=stored.session_factory, key=key)
    assert part_sheet.failure_reason is JobFailureReason.INTERNAL_ERROR


@pytest.mark.parametrize("job_state", [JobState.UPLOADED, JobState.TRANSCRIBING])
def test_a_sheet_waits_until_its_job_has_a_score(
    worker: JobWorker, stored: Stored, job_state: JobState
) -> None:
    add_part_sheet(stored=stored, pdf_bytes=pdf_with_ink_pages(page_count=1), job_state=job_state)

    assert not worker.run_next_part_sheet()


@pytest.mark.parametrize("job_state", [JobState.RETRYING_PAGE, JobState.REVIEWED])
def test_a_sheet_of_a_job_with_a_score_is_read(
    worker: JobWorker, stored: Stored, job_state: JobState
) -> None:
    add_part_sheet(stored=stored, pdf_bytes=pdf_with_ink_pages(page_count=1), job_state=job_state)

    assert worker.run_next_part_sheet()


def test_a_sheet_of_a_failed_job_is_not_read(worker: JobWorker, stored: Stored) -> None:
    key = add_part_sheet(stored=stored, pdf_bytes=pdf_with_ink_pages(page_count=1))
    with stored.session_factory() as session:
        JobRepository(session=session).mark_job_failed(
            job_id=key.job_id, failure_reason=JobFailureReason.INTERNAL_ERROR
        )
        session.commit()

    assert not worker.run_next_part_sheet()


def test_a_sheet_with_an_unreadable_page_keeps_the_pages_that_were_read(
    worker: JobWorker, stored: Stored, llm_client: ScriptedLlmClient
) -> None:
    llm_client.outcomes = (LlmRefusalError(message="refused", usage=SCRIPTED_USAGE),)
    key = add_part_sheet(stored=stored, pdf_bytes=pdf_with_ink_pages(page_count=2))

    worker.run_next_part_sheet()

    with stored.session_factory() as session:
        score = PartSheetRepository(session=session).get_read_score(key)
    assert score is not None
    assert [measure.provenance.page_number for measure in score.parts[0].measures] == [2]


def test_an_unexpected_error_fails_the_sheet_and_leaves_the_job(
    worker: JobWorker, stored: Stored, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*, pdf_bytes: bytes, settings: AppSettings) -> None:
        raise RuntimeError

    monkeypatch.setattr(part_sheet_reading, "page_images_from_pdf", broken)
    key = add_part_sheet(stored=stored, pdf_bytes=pdf_with_ink_pages(page_count=1))

    worker.run_next_work()

    part_sheet = load_part_sheet(session_factory=stored.session_factory, key=key)
    assert part_sheet.failure_reason is JobFailureReason.INTERNAL_ERROR
    with stored.session_factory() as session:
        job = JobRepository(session=session).get_job(key.job_id)
    assert job.state is JobState.READY_FOR_REVIEW

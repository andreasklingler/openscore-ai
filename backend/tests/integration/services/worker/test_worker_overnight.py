"""The overnight lane: what each lane takes, and how the overnight lane asks the AI."""

import asyncio
from collections.abc import Iterator
from dataclasses import replace

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings
from app.domain.jobs.job import MAXIMUM_OVERNIGHT_READ_RECOVERIES, Job, JobState
from app.domain.sheet.pages import PageMetadata
from app.domain.sheet.reading_choice import PerformerChoice, ReadingChoice, ReadingStaffChoice
from app.llm.calls.client import CompletionWindow
from app.llm.calls.delayed_client import DelayedLlmClient
from app.services.jobs.job_service import JobService, PdfUpload
from app.services.worker.worker import JobWorker, WorkerDependencies, WorkerLane
from app.storage.engine.database import create_database_engine, create_session_factory
from app.storage.engine.file_store import FileStore
from app.storage.repositories.job_repository import JobRepository, NewJob
from app.storage.repositories.reading_choice_repository import ReadingChoiceRepository
from tests.support.sample_pdfs import pdf_with_ink_pages
from tests.support.sample_surveys import survey_response
from tests.support.scripted_llm_client import ScriptedLlmClient


@pytest.fixture
def session_factory(app_settings: AppSettings) -> Iterator[sessionmaker[Session]]:
    engine = create_database_engine(app_settings.database_url)
    yield create_session_factory(engine)
    engine.dispose()


@pytest.fixture
def daytime(
    app_settings: AppSettings,
    session_factory: sessionmaker[Session],
    event_loop_runner: asyncio.Runner,
) -> WorkerDependencies:
    return WorkerDependencies(
        session_factory=session_factory,
        file_store=FileStore(data_directory=app_settings.data_directory),
        settings=app_settings,
        llm_client=ScriptedLlmClient(survey_outcome=survey_response()),
        event_loop_runner=event_loop_runner,
        lane=WorkerLane.DAYTIME,
    )


def _confirmed_overnight_job(dependencies: WorkerDependencies) -> Job:
    """A job the daytime lane surveyed and the user confirmed."""
    pdf_hash = dependencies.file_store.save_pdf(pdf_bytes=pdf_with_ink_pages(page_count=1))
    new_job = NewJob(
        upload_file_name="etude.pdf",
        pdf_sha256=pdf_hash.sha256_hex,
        check_parts_first=True,
        read_overnight=True,
    )
    with dependencies.session_factory() as session:
        job = JobRepository(session=session).create_job(new_job)
        session.commit()
    JobWorker(dependencies=dependencies).run_next_work()
    choice = ReadingChoice(
        staves=(ReadingStaffChoice(staff_number=1, performers=(PerformerChoice(name="Alt"),)),),
        metadata=PageMetadata(),
    )
    with dependencies.session_factory() as session:
        ReadingChoiceRepository(session=session).save_choice(job_id=job.id, choice=choice)
        session.commit()
    return job


def _state_of(*, dependencies: WorkerDependencies, job: Job) -> JobState:
    with dependencies.session_factory() as session:
        return JobRepository(session=session).get_job(job.id).state


def test_the_daytime_lane_leaves_a_confirmed_overnight_job_alone(
    daytime: WorkerDependencies,
) -> None:
    job = _confirmed_overnight_job(daytime)

    has_run_work = JobWorker(dependencies=daytime).run_next_work()

    assert not has_run_work
    assert _state_of(dependencies=daytime, job=job) is JobState.AWAITING_CHOICE


def test_the_overnight_lane_reads_it_with_delayed_requests(daytime: WorkerDependencies) -> None:
    job = _confirmed_overnight_job(daytime)
    llm_client = ScriptedLlmClient()
    delayed_client = DelayedLlmClient(
        client=llm_client, completion_window=CompletionWindow.EIGHT_HOURS
    )
    overnight = replace(daytime, llm_client=delayed_client, lane=WorkerLane.OVERNIGHT)

    JobWorker(dependencies=overnight).run_next_work()

    assert _state_of(dependencies=daytime, job=job) is JobState.READY_FOR_REVIEW
    windows = {request.completion_window for request in llm_client.requests}
    assert windows == {CompletionWindow.EIGHT_HOURS}


def test_a_cut_off_overnight_reading_waits_for_its_lane_again(
    daytime: WorkerDependencies,
) -> None:
    job = _confirmed_overnight_job(daytime)
    with daytime.session_factory() as session:
        JobRepository(session=session).set_job_state(job_id=job.id, state=JobState.TRANSCRIBING)
        session.commit()
    worker = JobWorker(dependencies=daytime)

    worker.recover_interrupted_jobs()

    assert not worker.run_next_work()
    assert _state_of(dependencies=daytime, job=job) is JobState.AWAITING_CHOICE


@pytest.mark.parametrize("is_offered", [False, True])
def test_an_upload_is_read_overnight_only_where_that_is_offered(
    daytime: WorkerDependencies, *, is_offered: bool
) -> None:
    settings = daytime.settings.model_copy(update={"overnight_reading_enabled": is_offered})
    job_service = JobService(
        session_factory=daytime.session_factory, file_store=daytime.file_store, settings=settings
    )
    upload = PdfUpload(
        file_name="etude.pdf", content=pdf_with_ink_pages(page_count=1), read_overnight=True
    )

    job = job_service.create_job_from_upload(upload).job

    JobWorker(dependencies=daytime).run_next_work()
    expected_state = JobState.AWAITING_CHOICE if is_offered else JobState.READY_FOR_REVIEW
    assert _state_of(dependencies=daytime, job=job) is expected_state


def test_an_overnight_reading_that_keeps_being_cut_off_fails_in_the_end(
    daytime: WorkerDependencies,
) -> None:
    job = _confirmed_overnight_job(daytime)
    worker = JobWorker(dependencies=daytime)
    states: list[JobState] = []

    for _ in range(MAXIMUM_OVERNIGHT_READ_RECOVERIES + 1):
        with daytime.session_factory() as session:
            JobRepository(session=session).set_job_state(job_id=job.id, state=JobState.TRANSCRIBING)
            session.commit()
        worker.recover_interrupted_jobs()
        states.append(_state_of(dependencies=daytime, job=job))

    expected = [JobState.AWAITING_CHOICE] * MAXIMUM_OVERNIGHT_READ_RECOVERIES
    assert states == [*expected, JobState.FAILED]

"""The worker's survey step: which page it looks at, what it stores and that it never blocks."""

import asyncio
import json
from collections.abc import Iterator
from dataclasses import replace

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings
from app.domain.jobs import Job, JobState
from app.domain.layout import PageLayout
from app.domain.score.voice_type import VoiceType
from app.llm.client import LlmResponse, LlmTokenUsage
from app.llm.errors import LlmRefusalError
from app.services.sheet_survey_step import page_to_survey
from app.services.sheet_transcription import SheetPage
from app.services.worker import JobWorker, WorkerDependencies
from app.storage.ai_usage_repository import AiUsageRepository
from app.storage.database import create_database_engine, create_session_factory
from app.storage.file_store import FileStore
from app.storage.job_repository import JobRepository, NewJob
from app.storage.score_version_repository import ScoreVersionRepository
from tests.sample_pdfs import pdf_with_ink_pages
from tests.sample_surveys import survey_response
from tests.scripted_llm_client import (
    SCRIPTED_TOKENS_PER_CALL,
    SCRIPTED_USAGE,
    ScriptedLlmClient,
)
from tests.unit.llm.survey.sample_outputs import (
    sample_survey_output,
    sample_survey_staff,
    sample_voice_performer,
)
from tests.unit.llm.transcription.sample_layouts import page_layout_with_staff_counts


@pytest.fixture
def session_factory(app_settings: AppSettings) -> Iterator[sessionmaker[Session]]:
    engine = create_database_engine(app_settings.database_url)
    yield create_session_factory(engine)
    engine.dispose()


def upload_job(*, dependencies: WorkerDependencies) -> Job:
    pdf_hash = dependencies.file_store.save_pdf(pdf_bytes=pdf_with_ink_pages(page_count=1))
    new_job = NewJob(upload_file_name="etude.pdf", pdf_sha256=pdf_hash.sha256_hex)
    with dependencies.session_factory() as session:
        job = JobRepository(session=session).create_job(new_job)
        session.commit()
    return job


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


def run_job(*, dependencies: WorkerDependencies, llm_client: ScriptedLlmClient) -> Job:
    """Upload a one-page sheet, let the worker run it and return the job as it is then."""
    job = upload_job(dependencies=dependencies)
    JobWorker(dependencies=replace(dependencies, llm_client=llm_client)).run_next_job()
    with dependencies.session_factory() as session:
        return JobRepository(session=session).get_job(job.id)


def survey_key_of(*, session_factory: sessionmaker[Session], job: Job) -> str | None:
    with session_factory() as session:
        return JobRepository(session=session).get_survey_key(job.id)


def test_the_sheet_is_surveyed_before_it_is_read(
    worker_dependencies: WorkerDependencies,
) -> None:
    llm_client = ScriptedLlmClient(survey_outcome=survey_response())

    job = run_job(dependencies=worker_dependencies, llm_client=llm_client)

    assert job.state is JobState.READY_FOR_REVIEW
    assert len(llm_client.survey_requests) == 1
    assert survey_key_of(session_factory=worker_dependencies.session_factory, job=job) is not None
    # The survey's tokens count toward the job, on top of the one page reading.
    assert job.tokens_used == 2 * SCRIPTED_TOKENS_PER_CALL
    with worker_dependencies.session_factory() as session:
        usage = AiUsageRepository(session=session).list_usage(job.id)
    used_models = {model_usage.model for model_usage in usage}
    assert worker_dependencies.settings.survey_model in used_models


def test_a_failed_survey_does_not_stop_the_job(
    worker_dependencies: WorkerDependencies,
) -> None:
    refusal = LlmRefusalError(
        message="refused", usage=LlmTokenUsage(input_tokens=0, output_tokens=0)
    )
    llm_client = ScriptedLlmClient(survey_outcome=refusal)

    job = run_job(dependencies=worker_dependencies, llm_client=llm_client)

    assert job.state is JobState.READY_FOR_REVIEW
    assert survey_key_of(session_factory=worker_dependencies.session_factory, job=job) is None


def sheet_page(*, page_number: int, page_layout: PageLayout | None) -> SheetPage:
    return SheetPage(page_number=page_number, png_bytes=b"png", page_layout=page_layout)


def test_the_first_page_with_staves_is_surveyed() -> None:
    title_page = sheet_page(page_number=1, page_layout=PageLayout(systems=()))
    music_page = sheet_page(page_number=2, page_layout=page_layout_with_staff_counts(2))

    surveyed_page = page_to_survey(pages=[title_page, music_page])

    assert surveyed_page == music_page


def test_the_first_page_is_surveyed_when_no_page_has_staves() -> None:
    first_page = sheet_page(page_number=1, page_layout=None)
    second_page = sheet_page(page_number=2, page_layout=PageLayout(systems=()))

    surveyed_page = page_to_survey(pages=[first_page, second_page])

    assert surveyed_page == first_page


def test_a_job_interrupted_while_surveying_runs_again(
    worker_dependencies: WorkerDependencies,
) -> None:
    job = upload_job(dependencies=worker_dependencies)
    with worker_dependencies.session_factory() as session:
        JobRepository(session=session).set_job_state(job_id=job.id, state=JobState.SURVEYING)
        session.commit()

    JobWorker(dependencies=worker_dependencies).recover_interrupted_jobs()

    with worker_dependencies.session_factory() as session:
        recovered_job = JobRepository(session=session).get_job(job.id)
    assert recovered_job.state is JobState.UPLOADED
    assert recovered_job.recovery_count == 1


def test_the_survey_names_the_part_and_gives_the_title(
    worker_dependencies: WorkerDependencies,
) -> None:
    staff = sample_survey_staff(
        staff_number=1, performers=[sample_voice_performer(voice_type="tenor")]
    )
    survey_output = sample_survey_output(staves=[staff])
    survey_output["title"] = "Abendlied"
    answer = LlmResponse(output_text=json.dumps(survey_output), usage=SCRIPTED_USAGE)

    job = run_job(
        dependencies=worker_dependencies, llm_client=ScriptedLlmClient(survey_outcome=answer)
    )

    with worker_dependencies.session_factory() as session:
        score = ScoreVersionRepository(session=session).get_current_version(job.id).score
    assert score.title == "Abendlied"
    assert [part.name for part in score.parts] == ["Tenor"]
    assert score.parts[0].voice_type is VoiceType.TENOR

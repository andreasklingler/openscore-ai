"""The worker lets the AI solve a new reading, and the review shows the result."""

import asyncio
import json
from collections.abc import Iterator
from dataclasses import replace

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.job import (
    Job,
    JobState,
)
from app.domain.review.model.issues import (
    IssueLevel,
)
from app.llm.calls.client import (
    LlmResponse,
)
from app.llm.calls.errors import (
    LlmRefusalError,
)
from app.services.review.review_service import (
    ReviewService,
    ReviewState,
    review_check_settings_from_app_settings,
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
from app.storage.repositories.ai_resolution_repository import (
    AiResolutionRepository,
)
from tests.integration.services.worker.test_worker import reload_job, upload_job
from tests.support.sample_pdfs import pdf_with_ink_pages
from tests.support.scripted_llm_client import (
    SCRIPTED_USAGE,
    ScriptedLlmClient,
    ScriptedOutcome,
    one_note_page_response,
)


@pytest.fixture
def session_factory(app_settings: AppSettings) -> Iterator[sessionmaker[Session]]:
    engine = create_database_engine(app_settings.database_url)
    yield create_session_factory(engine)
    engine.dispose()


def _as_read_answer() -> LlmResponse:
    verdicts = [
        {
            "doubt": number,
            "choice": "as_read",
            "fix_number": None,
            "pitch": None,
            "certainty": "sure",
        }
        for number in range(1, 4)
    ]
    return LlmResponse(output_text=json.dumps({"verdicts": verdicts}), usage=SCRIPTED_USAGE)


def _solving_settings(app_settings: AppSettings) -> AppSettings:
    # Every note counts as hard to read, so the one-note page has something to solve.
    return app_settings.model_copy(
        update={"review_ai_solving_enabled": True, "review_low_confidence_threshold": 1.0}
    )


def _read_one_page(
    *, settings: AppSettings, dependencies: WorkerDependencies, review_answer: ScriptedOutcome
) -> Job:
    client = ScriptedLlmClient(outcomes=[one_note_page_response()], then=review_answer)
    worker = JobWorker(dependencies=replace(dependencies, settings=settings, llm_client=client))
    job = upload_job(
        session_factory=dependencies.session_factory,
        file_store=dependencies.file_store,
        pdf_bytes=pdf_with_ink_pages(page_count=1),
    )
    worker.run_next_job()
    return reload_job(session_factory=dependencies.session_factory, job=job)


@pytest.fixture
def dependencies(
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


def _review_state(
    *, settings: AppSettings, dependencies: WorkerDependencies, job: Job
) -> ReviewState:
    review_service = ReviewService(
        session_factory=dependencies.session_factory,
        file_store=dependencies.file_store,
        check_settings=review_check_settings_from_app_settings(settings),
    )
    return asyncio.run(review_service.get_review_state(job.id))


def test_issues_the_ai_confirms_are_settled_in_the_review(
    app_settings: AppSettings, dependencies: WorkerDependencies
) -> None:
    settings = _solving_settings(app_settings)

    job = _read_one_page(
        settings=settings, dependencies=dependencies, review_answer=_as_read_answer()
    )

    state = _review_state(settings=settings, dependencies=dependencies, job=job)
    low_confidence = [issue for issue in state.open_issues if issue.check_name == "low_confidence"]
    assert job.state is JobState.READY_FOR_REVIEW
    assert low_confidence
    assert all(issue.is_settled for issue in low_confidence)


def test_a_failed_review_call_leaves_the_job_ready_with_its_cases(
    app_settings: AppSettings,
    dependencies: WorkerDependencies,
    session_factory: sessionmaker[Session],
) -> None:
    settings = _solving_settings(app_settings)
    refusal = LlmRefusalError(message="No.", usage=SCRIPTED_USAGE)

    job = _read_one_page(settings=settings, dependencies=dependencies, review_answer=refusal)

    with session_factory() as session:
        resolutions = AiResolutionRepository(session=session).list_resolutions(job.id)
    assert job.state is JobState.READY_FOR_REVIEW
    assert resolutions == ()


def test_the_review_asks_no_more_cases_than_the_limit(
    app_settings: AppSettings, dependencies: WorkerDependencies
) -> None:
    settings = _solving_settings(app_settings).model_copy(update={"review_ai_max_cases": 0})
    refusal = LlmRefusalError(message="No.", usage=SCRIPTED_USAGE)
    job = _read_one_page(settings=settings, dependencies=dependencies, review_answer=refusal)

    state = _review_state(settings=settings, dependencies=dependencies, job=job)

    assert state.open_issues
    assert all(
        issue.is_handled_automatically or issue.level is IssueLevel.PAGE
        for issue in state.open_issues
    )

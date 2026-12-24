"""The worker reads the prepared pages, saves version 1 or fails the job, and counts tokens."""

import asyncio
from collections.abc import Iterator
from dataclasses import dataclass, replace

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings
from app.domain.jobs.job import (
    Job,
    JobFailureReason,
    JobPage,
    JobState,
    PageFailureReason,
    PageStatus,
)
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION, SavedScoreVersion
from app.llm.calls.client import LlmClient
from app.llm.calls.errors import LlmRefusalError
from app.llm.providers.unconfigured_client import UnconfiguredLlmClient
from app.services.worker.worker import JobWorker, WorkerDependencies
from app.storage.engine.database import create_database_engine, create_session_factory
from app.storage.engine.file_store import FileStore
from app.storage.repositories.job_repository import JobRepository, NewJob
from app.storage.repositories.page_repository import PageRepository
from app.storage.repositories.score_version_repository import ScoreVersionRepository
from tests.support.sample_pdfs import blank_page, page_with_ink_box, pdf_from_pages
from tests.support.scripted_llm_client import (
    SCRIPTED_TOKENS_PER_CALL,
    SCRIPTED_USAGE,
    ScriptedLlmClient,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkerHarness:
    """A worker on a fresh database, with helpers to upload jobs and look at the results."""

    dependencies: WorkerDependencies

    def worker(self, *, llm_client: LlmClient) -> JobWorker:
        return JobWorker(dependencies=replace(self.dependencies, llm_client=llm_client))

    def upload_two_page_job(self) -> Job:
        # Different images, so each page has its own stored result and its own AI call.
        pdf_bytes = pdf_from_pages(pages=[page_with_ink_box(), blank_page()])
        pdf_hash = self.dependencies.file_store.save_pdf(pdf_bytes=pdf_bytes)
        new_job = NewJob(upload_file_name="etude.pdf", pdf_sha256=pdf_hash.sha256_hex)
        with self.dependencies.session_factory() as session:
            job = JobRepository(session=session).create_job(new_job)
            session.commit()
        return job

    def reload_job(self, job: Job) -> Job:
        with self.dependencies.session_factory() as session:
            return JobRepository(session=session).get_job(job.id)

    def list_pages(self, job: Job) -> list[JobPage]:
        with self.dependencies.session_factory() as session:
            return PageRepository(session=session).list_pages(job.id)

    def current_score_version(self, job: Job) -> SavedScoreVersion:
        with self.dependencies.session_factory() as session:
            return ScoreVersionRepository(session=session).get_current_version(job.id)


@pytest.fixture
def session_factory(app_settings: AppSettings) -> Iterator[sessionmaker[Session]]:
    engine = create_database_engine(app_settings.database_url)
    yield create_session_factory(engine)
    engine.dispose()


@pytest.fixture
def harness(
    app_settings: AppSettings,
    session_factory: sessionmaker[Session],
    event_loop_runner: asyncio.Runner,
) -> WorkerHarness:
    dependencies = WorkerDependencies(
        session_factory=session_factory,
        file_store=FileStore(data_directory=app_settings.data_directory),
        settings=app_settings,
        llm_client=ScriptedLlmClient(),
        event_loop_runner=event_loop_runner,
    )
    return WorkerHarness(dependencies=dependencies)


def refusal() -> LlmRefusalError:
    return LlmRefusalError(message="refused", usage=SCRIPTED_USAGE)


def test_version_1_holds_the_measures_of_every_page_and_the_tokens_are_counted(
    harness: WorkerHarness,
) -> None:
    job = harness.upload_two_page_job()

    harness.worker(llm_client=ScriptedLlmClient()).run_next_job()

    saved_version = harness.current_score_version(job)
    assert saved_version.version == FIRST_SCORE_VERSION
    measures = saved_version.score.parts[0].measures
    assert [str(measure.element_id) for measure in measures] == ["P1-pg1-m1", "P1-pg2-m1"]
    read_job = harness.reload_job(job)
    assert read_job.state is JobState.READY_FOR_REVIEW
    assert read_job.tokens_used == 2 * SCRIPTED_TOKENS_PER_CALL


def test_a_page_that_fails_is_marked_failed_and_the_job_still_goes_to_review(
    harness: WorkerHarness,
) -> None:
    job = harness.upload_two_page_job()

    harness.worker(llm_client=ScriptedLlmClient(outcomes=[refusal()])).run_next_job()

    pages = harness.list_pages(job)
    assert [page.status for page in pages] == [PageStatus.FAILED, PageStatus.OK]
    assert pages[0].failure_reason is PageFailureReason.REFUSED
    read_job = harness.reload_job(job)
    assert read_job.state is JobState.READY_FOR_REVIEW
    # The refused attempt's tokens count too.
    assert read_job.tokens_used == 2 * SCRIPTED_TOKENS_PER_CALL


def test_a_job_whose_pages_all_fail_fails_with_all_pages_failed(harness: WorkerHarness) -> None:
    job = harness.upload_two_page_job()

    harness.worker(llm_client=UnconfiguredLlmClient()).run_next_job()

    assert harness.reload_job(job).failure_reason is JobFailureReason.ALL_PAGES_FAILED
    page_failure_reasons = [page.failure_reason for page in harness.list_pages(job)]
    assert page_failure_reasons == [
        PageFailureReason.REQUEST_REJECTED,
        PageFailureReason.REQUEST_REJECTED,
    ]


def test_a_sheet_read_before_is_read_from_the_stored_results_for_free(
    harness: WorkerHarness,
) -> None:
    llm_client = ScriptedLlmClient()
    worker = harness.worker(llm_client=llm_client)
    harness.upload_two_page_job()
    worker.run_next_job()
    calls_for_the_first_job = len(llm_client.requests)
    second_job = harness.upload_two_page_job()

    worker.run_next_job()

    assert len(llm_client.requests) == calls_for_the_first_job
    read_job = harness.reload_job(second_job)
    assert read_job.state is JobState.READY_FOR_REVIEW
    assert read_job.tokens_used == 0


def test_pages_after_the_sheet_token_limit_fail_with_budget_exceeded(
    harness: WorkerHarness,
) -> None:
    one_call_settings = harness.dependencies.settings.model_copy(
        update={"sheet_token_limit": SCRIPTED_TOKENS_PER_CALL}
    )
    dependencies = replace(harness.dependencies, settings=one_call_settings)
    job = harness.upload_two_page_job()

    JobWorker(dependencies=dependencies).run_next_job()

    pages = harness.list_pages(job)
    assert [page.status for page in pages] == [PageStatus.OK, PageStatus.FAILED]
    assert pages[1].failure_reason is PageFailureReason.BUDGET_EXCEEDED

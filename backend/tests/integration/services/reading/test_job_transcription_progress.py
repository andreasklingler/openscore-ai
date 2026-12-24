from collections.abc import Iterator

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.ai_usage import (
    ModelTokenUsage,
)
from app.domain.jobs.job import (
    Job,
    JobPage,
    PageFailureReason,
    PageStatus,
)
from app.domain.sheet.pages import (
    FailedPage,
)
from app.llm.calls.client import (
    LlmTokenUsage,
)
from app.services.reading.job_transcription_progress import (
    JobPageProgress,
    JobTokenBudget,
    ModelTokenLimit,
    OwnLimitTokenBudget,
)
from app.services.reading.sheet_arrangement import (
    ReadSheetPage,
)
from app.storage.engine.database import (
    create_database_engine,
    create_session_factory,
)
from app.storage.repositories.ai_usage_repository import (
    AiUsageRepository,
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
from tests.unit.llm.transcription.sample_voiced_outputs import (
    sample_voiced_page_output,
    validated_voiced,
)

IMAGE_SHA256 = "1" * 64
USAGE = LlmTokenUsage(input_tokens=30, output_tokens=20)


@pytest.fixture
def session_factory(app_settings: AppSettings) -> Iterator[sessionmaker[Session]]:
    engine = create_database_engine(app_settings.database_url)
    yield create_session_factory(engine)
    engine.dispose()


@pytest.fixture
def job(session_factory: sessionmaker[Session]) -> Job:
    with session_factory() as session:
        new_job = NewJob(upload_file_name="etude.pdf", pdf_sha256="a" * 64)
        created_job = JobRepository(session=session).create_job(new_job)
        page = PageKey(job_id=created_job.id, page_number=1)
        PageRepository(session=session).save_prepared_page(
            PreparedPage(page=page, image_sha256=IMAGE_SHA256)
        )
        session.commit()
    return created_job


def limit_of(token_limit: int) -> ModelTokenLimit:
    return ModelTokenLimit(model="test-model", token_limit=token_limit)


def reload_tokens_used(*, session_factory: sessionmaker[Session], job: Job) -> int:
    with session_factory() as session:
        return JobRepository(session=session).get_job(job.id).tokens_used


def first_page(*, session_factory: sessionmaker[Session], job: Job) -> JobPage:
    with session_factory() as session:
        return PageRepository(session=session).list_pages(job.id)[0]


def test_the_budget_adds_each_attempt_to_the_job_at_once(
    session_factory: sessionmaker[Session], job: Job
) -> None:
    budget = JobTokenBudget(job=job, session_factory=session_factory, model_limit=limit_of(1000))

    budget.record_usage(usage=USAGE)
    budget.record_usage(usage=USAGE)

    assert reload_tokens_used(session_factory=session_factory, job=job) == 100


def test_the_budget_runs_out_at_the_limit_counting_earlier_tokens(
    session_factory: sessionmaker[Session], job: Job
) -> None:
    with session_factory() as session:
        job_with_earlier_tokens = JobRepository(session=session).add_tokens_used(
            job_id=job.id, tokens=50
        )
        session.commit()
    budget = JobTokenBudget(
        job=job_with_earlier_tokens, session_factory=session_factory, model_limit=limit_of(100)
    )
    assert budget.has_tokens_left()

    budget.record_usage(usage=USAGE)

    assert not budget.has_tokens_left()


def test_a_started_page_is_reading(session_factory: sessionmaker[Session], job: Job) -> None:
    progress = JobPageProgress(job_id=job.id, session_factory=session_factory)

    progress.page_started(page_number=1)

    assert first_page(session_factory=session_factory, job=job).status is PageStatus.READING


def test_a_read_page_is_ok(session_factory: sessionmaker[Session], job: Job) -> None:
    progress = JobPageProgress(job_id=job.id, session_factory=session_factory)
    progress.page_started(page_number=1)

    progress.page_finished(
        page=ReadSheetPage(
            page_number=1,
            output=validated_voiced(sample_voiced_page_output(measures=[])),
            page_layout=None,
        )
    )

    assert first_page(session_factory=session_factory, job=job).status is PageStatus.OK


def test_a_page_that_could_not_be_read_is_failed_with_its_reason(
    session_factory: sessionmaker[Session], job: Job
) -> None:
    progress = JobPageProgress(job_id=job.id, session_factory=session_factory)
    progress.page_started(page_number=1)

    progress.page_finished(page=FailedPage(page_number=1, reason=PageFailureReason.REFUSED))

    page = first_page(session_factory=session_factory, job=job)
    assert page.status is PageStatus.FAILED
    assert page.failure_reason is PageFailureReason.REFUSED


def test_a_page_retry_has_its_own_limit_even_after_the_sheet_budget_ran_out(
    session_factory: sessionmaker[Session], job: Job
) -> None:
    with session_factory() as session:
        JobRepository(session=session).add_tokens_used(job_id=job.id, tokens=5000)
        session.commit()

    budget = OwnLimitTokenBudget(
        job_id=job.id, session_factory=session_factory, model_limit=limit_of(60)
    )

    assert budget.has_tokens_left()
    budget.record_usage(usage=USAGE)
    assert budget.has_tokens_left()
    budget.record_usage(usage=USAGE)
    assert not budget.has_tokens_left()


def test_a_page_retry_adds_each_attempt_to_the_job(
    session_factory: sessionmaker[Session], job: Job
) -> None:
    budget = OwnLimitTokenBudget(
        job_id=job.id, session_factory=session_factory, model_limit=limit_of(1000)
    )

    budget.record_usage(usage=USAGE)

    assert reload_tokens_used(session_factory=session_factory, job=job) == 50


def test_the_budgets_keep_the_input_and_output_tokens_of_each_model(
    session_factory: sessionmaker[Session], job: Job
) -> None:
    job_budget = JobTokenBudget(
        job=job, session_factory=session_factory, model_limit=limit_of(1000)
    )
    retry_budget = OwnLimitTokenBudget(
        job_id=job.id,
        session_factory=session_factory,
        model_limit=ModelTokenLimit(model="other-model", token_limit=1000),
    )

    job_budget.record_usage(usage=USAGE)
    job_budget.record_usage(usage=USAGE)
    retry_budget.record_usage(usage=USAGE)

    with session_factory() as session:
        model_usages = AiUsageRepository(session=session).list_usage(job.id)
    assert model_usages == (
        ModelTokenUsage(model="other-model", input_tokens=30, output_tokens=20),
        ModelTokenUsage(model="test-model", input_tokens=60, output_tokens=40),
    )

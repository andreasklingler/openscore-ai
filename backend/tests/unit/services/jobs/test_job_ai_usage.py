from datetime import UTC, datetime
from uuid import UUID

import pytest

from app.core.config import ModelPrice
from app.domain.jobs.ai_usage import JobAiUsage, ModelTokenUsage
from app.domain.jobs.job import Job, JobId, JobState
from app.services.jobs.job_ai_usage import job_ai_usage
from app.services.jobs.job_service import JobWithPages

PRICES = {"reader": ModelPrice(input_usd_per_million_tokens=2, output_usd_per_million_tokens=10)}
READER_USAGE = ModelTokenUsage(model="reader", input_tokens=8_000, output_tokens=21_000)


def job_with_usage(*, tokens_used: int, model_usages: tuple[ModelTokenUsage, ...]) -> JobWithPages:
    now = datetime(2026, 12, 22, tzinfo=UTC)
    job = Job(
        id=JobId(UUID(int=1)),
        upload_file_name="etude.pdf",
        pdf_sha256="a" * 64,
        state=JobState.READY_FOR_REVIEW,
        failure_reason=None,
        page_count=1,
        tokens_used=tokens_used,
        recovery_count=0,
        created_at=now,
        updated_at=now,
    )
    return JobWithPages(
        job=job,
        pages=(),
        model_usages=model_usages,
        has_reading_choice=False,
        scan_count=1,
        score_saved_at=None,
    )


def test_the_cost_uses_the_price_of_each_model() -> None:
    job_with_pages = job_with_usage(tokens_used=29_000, model_usages=(READER_USAGE,))

    usage = job_ai_usage(job_with_pages=job_with_pages, model_prices=PRICES)

    assert usage is not None
    assert usage.cost_usd == pytest.approx(0.226)
    assert (usage.input_tokens, usage.output_tokens) == (8_000, 21_000)


def test_one_model_without_a_price_leaves_the_whole_cost_out() -> None:
    survey_usage = ModelTokenUsage(model="survey", input_tokens=100, output_tokens=100)
    job_with_pages = job_with_usage(tokens_used=29_200, model_usages=(READER_USAGE, survey_usage))

    usage = job_ai_usage(job_with_pages=job_with_pages, model_prices=PRICES)

    assert usage == JobAiUsage(input_tokens=8_100, output_tokens=21_100, cost_usd=None)


def test_a_job_that_made_no_call_cost_nothing() -> None:
    job_with_pages = job_with_usage(tokens_used=0, model_usages=())

    usage = job_ai_usage(job_with_pages=job_with_pages, model_prices=PRICES)

    assert usage == JobAiUsage(input_tokens=0, output_tokens=0, cost_usd=0.0)


@pytest.mark.parametrize("model_usages", [(), (READER_USAGE,)])
def test_tokens_used_before_usage_was_recorded_leave_it_unknown(
    model_usages: tuple[ModelTokenUsage, ...],
) -> None:
    job_with_pages = job_with_usage(tokens_used=58_000, model_usages=model_usages)

    assert job_ai_usage(job_with_pages=job_with_pages, model_prices=PRICES) is None

import pytest

from app.core.config import (
    ModelPrice,
)
from app.evaluation.runs.reading_cost import (
    reading_cost_summary,
)
from app.services.reading.sheet_transcription import (
    PageReadingCost,
)

PRICE = ModelPrice(input_usd_per_million_tokens=2, output_usd_per_million_tokens=10)


def page_cost(
    *, page_number: int, call_duration_seconds: float | None, from_stored_result: bool = False
) -> PageReadingCost:
    return PageReadingCost(
        page_number=page_number,
        input_tokens=1_000,
        output_tokens=3_000,
        call_duration_seconds=call_duration_seconds,
        from_stored_result=from_stored_result,
    )


def test_tokens_cost_the_input_and_output_price_per_million() -> None:
    # 1,000 input tokens at $2 plus 3,000 output tokens at $10 per million.
    assert PRICE.cost_usd(input_tokens=1_000, output_tokens=3_000) == pytest.approx(0.032)


def test_the_summary_averages_time_tokens_and_cost_over_the_read_pages() -> None:
    summary = reading_cost_summary(
        page_costs=[
            page_cost(page_number=1, call_duration_seconds=30.0),
            page_cost(page_number=2, call_duration_seconds=50.0, from_stored_result=True),
        ],
        price=PRICE,
    )

    assert summary.read_page_count == 2
    assert summary.timed_page_count == 2
    assert (summary.input_tokens, summary.output_tokens) == (2_000, 6_000)
    assert summary.seconds_per_page == 40.0
    assert summary.tokens_per_page == 4_000
    assert summary.cost_per_page_usd == pytest.approx(0.032)


def test_pages_stored_before_durations_were_recorded_are_left_out_of_the_time_only() -> None:
    summary = reading_cost_summary(
        page_costs=[
            page_cost(page_number=1, call_duration_seconds=30.0),
            page_cost(page_number=2, call_duration_seconds=None),
        ],
        price=PRICE,
    )

    assert summary.timed_page_count == 1
    assert summary.seconds_per_page == 30.0
    assert summary.tokens_per_page == 4_000


def test_without_a_price_the_cost_is_not_available() -> None:
    summary = reading_cost_summary(
        page_costs=[page_cost(page_number=1, call_duration_seconds=30.0)], price=None
    )

    assert summary.cost_per_page_usd is None
    assert summary.tokens_per_page == 4_000


def test_without_read_pages_every_average_is_not_available() -> None:
    summary = reading_cost_summary(page_costs=[], price=PRICE)

    assert summary.read_page_count == 0
    assert summary.seconds_per_page is None
    assert summary.tokens_per_page is None
    assert summary.cost_per_page_usd is None

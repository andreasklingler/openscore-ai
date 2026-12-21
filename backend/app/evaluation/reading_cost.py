"""Reading time and cost per page, from the AI answers a sheet was read with.

Each page's AI answer keeps the tokens and duration of the call that made it, also when a
later run reuses it from the store. So the numbers describe what reading a page costs with
this setup, not what this run paid; the run's own spend is `tokens_used`
(docs/spec/modules/evaluation.md#report).
"""

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from app.core.config import ModelPrice
from app.services.sheet_transcription import PageReadingCost

TOKENS_PER_MILLION = 1_000_000


class ReadingCostSummary(BaseModel):
    """Reading time, tokens and cost per page over the pages that got an AI answer.

    Failed attempts are not in these numbers. Averages are `None` ("n/a") when there is
    nothing to average over.

    Attributes:
        read_page_count: Pages with an AI answer, stored or new.
        timed_page_count: Of those, pages whose call duration is known; answers stored before
            durations were recorded have none.
        input_tokens: Input tokens of the answers, summed.
        output_tokens: Output tokens of the answers, reasoning tokens included, summed.
        seconds_per_page: Mean call duration over the timed pages.
        tokens_per_page: Mean input plus output tokens over the read pages.
        cost_per_page_usd: Mean cost in US dollars over the read pages; `None` also when the
            model has no price in the settings.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    read_page_count: int
    timed_page_count: int
    input_tokens: int
    output_tokens: int
    seconds_per_page: float | None
    tokens_per_page: float | None
    cost_per_page_usd: float | None


def reading_cost_summary(
    *, page_costs: Sequence[PageReadingCost], price: ModelPrice | None
) -> ReadingCostSummary:
    """Sum the pages' tokens and durations and divide them by the pages they come from.

    Args:
        page_costs: The cost of each page's AI answer, from one sheet or from every sheet.
        price: The price of the model the pages were read with, or None when it is not set.
    """
    read_page_count = len(page_costs)
    call_durations = [
        cost.call_duration_seconds for cost in page_costs if cost.call_duration_seconds is not None
    ]
    input_tokens = sum(cost.input_tokens for cost in page_costs)
    output_tokens = sum(cost.output_tokens for cost in page_costs)
    cost_per_page_usd = None
    if price is not None:
        total_cost = cost_usd(input_tokens=input_tokens, output_tokens=output_tokens, price=price)
        cost_per_page_usd = _mean_or_none(total=total_cost, count=read_page_count)
    return ReadingCostSummary(
        read_page_count=read_page_count,
        timed_page_count=len(call_durations),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        seconds_per_page=_mean_or_none(total=sum(call_durations), count=len(call_durations)),
        tokens_per_page=_mean_or_none(total=input_tokens + output_tokens, count=read_page_count),
        cost_per_page_usd=cost_per_page_usd,
    )


def cost_usd(*, input_tokens: int, output_tokens: int, price: ModelPrice) -> float:
    """What the tokens cost in US dollars at the model's price."""
    input_cost = input_tokens * price.input_usd_per_million_tokens / TOKENS_PER_MILLION
    output_cost = output_tokens * price.output_usd_per_million_tokens / TOKENS_PER_MILLION
    return input_cost + output_cost


def _mean_or_none(*, total: float, count: int) -> float | None:
    """`total / count`, or `None` when there is nothing to average over."""
    if count == 0:
        return None
    return total / count

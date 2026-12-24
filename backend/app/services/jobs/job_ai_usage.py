"""Sum a job's token usage and price it with the prices from the settings."""

from collections.abc import Mapping

from app.core.config import (
    ModelPrice,
)
from app.domain.jobs.ai_usage import (
    JobAiUsage,
    ModelTokenUsage,
)
from app.services.jobs.job_service import (
    JobWithPages,
)


def job_ai_usage(
    *, job_with_pages: JobWithPages, model_prices: Mapping[str, ModelPrice]
) -> JobAiUsage | None:
    """What the job's AI calls used and cost, or None when that is not fully recorded.

    Jobs read before the usage per model was stored only have the total in `tokens_used`. A
    later page retry of such a job records its own tokens only, so the recorded tokens stay
    below the total.
    """
    model_usages = job_with_pages.model_usages
    input_tokens = sum(usage.input_tokens for usage in model_usages)
    output_tokens = sum(usage.output_tokens for usage in model_usages)
    if input_tokens + output_tokens < job_with_pages.job.tokens_used:
        return None
    cost_usd = _total_cost_usd(model_usages=model_usages, model_prices=model_prices)
    return JobAiUsage(input_tokens=input_tokens, output_tokens=output_tokens, cost_usd=cost_usd)


def _total_cost_usd(
    *, model_usages: tuple[ModelTokenUsage, ...], model_prices: Mapping[str, ModelPrice]
) -> float | None:
    """The cost over all models, or None when one of them has no price."""
    total_cost_usd = 0.0
    for usage in model_usages:
        price = model_prices.get(usage.model)
        if price is None:
            return None
        total_cost_usd += price.cost_usd(
            input_tokens=usage.input_tokens, output_tokens=usage.output_tokens
        )
    return total_cost_usd

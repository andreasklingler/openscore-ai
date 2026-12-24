from app.llm.calls.client import LlmTokenUsage
from app.llm.calls.sheet_budget import InMemorySheetBudget


def test_budget_at_the_limit_has_no_tokens_left() -> None:
    budget = InMemorySheetBudget(token_limit=1000, tokens_already_used=1000)

    assert budget.has_tokens_left() is False


def test_recorded_usage_can_use_up_the_budget() -> None:
    budget = InMemorySheetBudget(token_limit=1000, tokens_already_used=0)

    budget.record_usage(usage=LlmTokenUsage(input_tokens=700, output_tokens=400))

    assert budget.has_tokens_left() is False

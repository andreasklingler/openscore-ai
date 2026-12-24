import pytest

from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.llm.calls.client import (
    LlmTokenUsage,
)
from app.llm.calls.sheet_budget import (
    InMemorySheetBudget,
)


def test_budget_with_tokens_below_the_limit_has_tokens_left() -> None:
    budget = InMemorySheetBudget(token_limit=1000, tokens_already_used=999)

    assert budget.has_tokens_left() is True


def test_budget_at_the_limit_has_no_tokens_left() -> None:
    budget = InMemorySheetBudget(token_limit=1000, tokens_already_used=1000)

    assert budget.has_tokens_left() is False


def test_recorded_usage_adds_input_and_output_tokens() -> None:
    budget = InMemorySheetBudget(token_limit=1000, tokens_already_used=100)

    budget.record_usage(usage=LlmTokenUsage(input_tokens=300, output_tokens=200))

    assert budget.tokens_used == 600


def test_recorded_usage_can_use_up_the_budget() -> None:
    budget = InMemorySheetBudget(token_limit=1000, tokens_already_used=0)

    budget.record_usage(usage=LlmTokenUsage(input_tokens=700, output_tokens=400))

    assert budget.has_tokens_left() is False


def test_budget_rejects_a_limit_of_zero() -> None:
    with pytest.raises(InvalidDomainValueError, match="token_limit"):
        InMemorySheetBudget(token_limit=0, tokens_already_used=0)


def test_budget_rejects_negative_tokens_already_used() -> None:
    with pytest.raises(InvalidDomainValueError, match="tokens_already_used"):
        InMemorySheetBudget(token_limit=1000, tokens_already_used=-1)

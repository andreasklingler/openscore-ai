"""The token budget of one sheet, which stops runaway costs.

The stage asks the budget before every attempt and records the tokens of every attempt,
successful or not. The worker decides where the count lives: it keeps the tokens used per job
in the database, so the budget holds across crashes and page retries.
"""

from typing import Protocol

from app.domain.shared.validation import (
    require_at_least,
)
from app.llm.calls.client import (
    LlmTokenUsage,
)

MINIMUM_TOKEN_LIMIT = 1


class SheetBudget(Protocol):
    """Tokens one sheet may still use."""

    def has_tokens_left(self) -> bool:
        """Whether another attempt may start."""
        ...

    def record_usage(self, *, usage: LlmTokenUsage) -> None:
        """Add the tokens of one finished attempt, failed attempts included."""
        ...


class InMemorySheetBudget:
    """A `SheetBudget` that counts in memory, starting from the tokens already used.

    An attempt may start while any token is left, so the attempts running when the
    limit is reached can go over it, each by up to its input and `max_output_tokens`: for
    each page read at once, one per system when read by system, or two for its marks and
    lyrics. The limit stops runaway costs; it is not an exact cap.
    """

    def __init__(self, *, token_limit: int, tokens_already_used: int) -> None:
        """Create the budget.

        Args:
            token_limit: Tokens the sheet may use in total, at least 1.
            tokens_already_used: Tokens the sheet used before, for example before a crash.
        """
        require_at_least(field_name="token_limit", value=token_limit, minimum=MINIMUM_TOKEN_LIMIT)
        require_at_least(field_name="tokens_already_used", value=tokens_already_used, minimum=0)
        self._token_limit = token_limit
        self._tokens_used = tokens_already_used

    @property
    def tokens_used(self) -> int:
        """Input and output tokens used so far."""
        return self._tokens_used

    def has_tokens_left(self) -> bool:
        """Whether fewer tokens than the limit were used."""
        return self._tokens_used < self._token_limit

    def record_usage(self, *, usage: LlmTokenUsage) -> None:
        """Add the input and output tokens of one finished attempt."""
        self._tokens_used += usage.input_tokens + usage.output_tokens

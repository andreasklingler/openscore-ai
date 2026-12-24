"""Errors of LLM calls and stages (see the errors table in docs/spec/modules/transcription.md).

Every `LlmCallError` carries the tokens the failed attempt used, so they count toward the sheet
budget. `InvalidLlmOutputError` and `SheetBudgetExceededError` are raised when a stage gives up.
The transcription service catches them and every `LlmCallError` per page, so one failed page
never ends the job. `StoredResultMismatchError` is different: it marks a caller bug.
"""

from http import HTTPStatus
from typing import ClassVar

from app.domain.shared.errors import (
    ErrorCode,
    OpenScoreError,
)
from app.llm.calls.client import (
    LlmTokenUsage,
)


class LlmNotConfiguredError(OpenScoreError):
    """No API key is configured for the AI provider."""

    error_code: ClassVar[ErrorCode] = ErrorCode.LLM_NOT_CONFIGURED
    http_status: ClassVar[HTTPStatus] = HTTPStatus.SERVICE_UNAVAILABLE


class LlmCallError(OpenScoreError):
    """Base class of errors from one attempt of an LLM call. Raise a subclass."""

    error_code: ClassVar[ErrorCode] = ErrorCode.LLM_CALL_FAILED
    http_status: ClassVar[HTTPStatus] = HTTPStatus.BAD_GATEWAY

    def __init__(self, *, message: str, usage: LlmTokenUsage) -> None:
        """Create the error.

        Args:
            message: A short explanation. Never put the prompt, image or output in it.
            usage: Tokens the failed attempt used; zero when the provider charged nothing.
        """
        super().__init__(message=message)
        self.usage = usage


class TransientLlmError(LlmCallError):
    """A timeout, connection problem, server error or rate limit. The stage may retry."""


class LlmRefusalError(LlmCallError):
    """The model refused, or the provider's content filter stopped the output. Not retried."""


class LlmRequestRejectedError(LlmCallError):
    """The provider rejected the request (bad key, unknown model, invalid schema). Not retried."""


class LlmOutputTruncatedError(LlmCallError):
    """The output hit `max_output_tokens`. Not retried: the same request would cut off again."""


class InvalidLlmOutputError(OpenScoreError):
    """The AI output did not match the output schema, also after the last retry."""

    error_code: ClassVar[ErrorCode] = ErrorCode.LLM_OUTPUT_INVALID
    http_status: ClassVar[HTTPStatus] = HTTPStatus.BAD_GATEWAY


class SheetBudgetExceededError(OpenScoreError):
    """The sheet used up its token budget, so no further attempt is started."""

    error_code: ClassVar[ErrorCode] = ErrorCode.SHEET_BUDGET_EXCEEDED
    http_status: ClassVar[HTTPStatus] = HTTPStatus.SERVICE_UNAVAILABLE


class StoredResultMismatchError(ValueError):
    """A result and a cache key disagree, or a record follows another schema version.

    Both mean a caller bug: a result is stored under the key it was asked with, and records
    are only looked up with the current schema version.
    """

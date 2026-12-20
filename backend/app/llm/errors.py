"""Errors of one LLM call (see the errors table in docs/spec/modules/transcription.md).

Every error carries the tokens the failed attempt used, so they count toward the sheet budget.
The transcription service catches them per page, so one failed page never ends the job.
"""

from http import HTTPStatus
from typing import ClassVar

from app.domain.errors import ErrorCode, OpenScoreError
from app.llm.client import LlmTokenUsage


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

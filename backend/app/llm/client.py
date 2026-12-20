"""The provider-agnostic LLM client interface (see docs/spec/modules/transcription.md).

Stages build an `LlmRequest` and call `LlmClient.complete`. One call is one attempt: retries,
budgets and output validation belong to the stage. Nothing here knows about music.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import NewType, Protocol

from pydantic import JsonValue

PromptVersion = NewType("PromptVersion", str)
"""Version of a prompt file, for example `transcription/v1`. Recorded with every result."""

JsonSchema = Mapping[str, JsonValue]
"""A JSON schema, generated from a Pydantic output model with `model_json_schema()`."""


class LlmProvider(StrEnum):
    """The AI providers we can call. Recorded with every result and part of the cache key."""

    OPENAI = "openai"


class ImageMediaType(StrEnum):
    """Image formats that can be sent to a provider."""

    PNG = "image/png"
    JPEG = "image/jpeg"


@dataclass(frozen=True, slots=True, kw_only=True)
class LlmImage:
    """An image sent to the model, for example one rendered page."""

    media_type: ImageMediaType
    data: bytes


@dataclass(frozen=True, slots=True, kw_only=True)
class LlmTokenUsage:
    """Tokens one attempt used. Every attempt, failed or not, counts toward the sheet budget."""

    input_tokens: int
    output_tokens: int

    def __post_init__(self) -> None:
        """Reject negative token counts."""
        if self.input_tokens < 0 or self.output_tokens < 0:
            message = "Token counts must not be negative."
            raise ValueError(message)


NO_TOKENS_USED = LlmTokenUsage(input_tokens=0, output_tokens=0)
"""Usage of an attempt that failed before the provider charged anything."""


@dataclass(frozen=True, slots=True, kw_only=True)
class LlmRequest:
    """Everything one attempt needs. Model, temperature, limits and timeout come from config.

    `output_json_schema` must be accepted by the provider's strict structured-output mode, and
    `output_schema_name` names it (letters, digits, `_` and `-` only).
    """

    model: str
    temperature: float
    prompt_version: PromptVersion
    instructions: str
    page_image: LlmImage
    output_schema_name: str
    output_json_schema: JsonSchema
    max_output_tokens: int
    timeout_seconds: float


@dataclass(frozen=True, slots=True, kw_only=True)
class LlmResponse:
    """The result of a successful attempt.

    `output_text` is the raw JSON string. The stage validates it with `model_validate_json`,
    so no untyped dicts cross this interface.
    """

    output_text: str
    usage: LlmTokenUsage


class LlmClient(Protocol):
    """One attempt of one structured-output call to any provider, with a timeout.

    Implementations never retry. They raise a subclass of `LlmCallError` (see `app.llm.errors`)
    when the attempt fails, carrying the tokens it used.
    """

    @property
    def provider(self) -> LlmProvider:
        """The provider this client calls."""
        ...

    async def complete(self, *, request: LlmRequest) -> LlmResponse:
        """Send the request once and return the raw JSON output with its token usage."""
        ...

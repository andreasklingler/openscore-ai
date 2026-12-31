"""The provider-agnostic LLM client interface (see docs/spec/modules/transcription.md).

Stages build an `LlmRequest` and call `LlmClient.complete`. One call is one attempt: retries,
budgets and output validation belong to the stage. Nothing here knows about music.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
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


class ReasoningEffort(StrEnum):
    """How long a reasoning model may think before it answers. Less is faster and cheaper.

    The values are the ones the OpenAI Responses API takes; other providers map them.
    """

    NONE = "none"
    MINIMAL = "minimal"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class CompletionWindow(StrEnum):
    """How long the provider may take over a delayed answer, which costs less than one at once."""

    TWO_HOURS = "2h"
    EIGHT_HOURS = "8h"


class ImageMediaType(StrEnum):
    """Image formats that can be sent to a provider."""

    PNG = "image/png"
    JPEG = "image/jpeg"


class ImageDetail(StrEnum):
    """How finely the model looks at an image."""

    HIGH = "high"
    """The provider may shrink a large image first."""
    ORIGINAL = "original"
    """The image keeps its size, so fine strokes survive; costs more input tokens."""


@dataclass(frozen=True, slots=True, kw_only=True)
class LlmImage:
    """An image sent to the model, for example one rendered page.

    The bytes are left out of `repr`, so a page never ends up in a log or a traceback.
    """

    media_type: ImageMediaType
    data: bytes = field(repr=False)
    detail: ImageDetail = ImageDetail.HIGH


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


SCHEMA_NAME_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")
"""Schema names providers accept: letters, digits, `_` and `-`, at most 64 characters."""


@dataclass(frozen=True, slots=True, kw_only=True)
class LlmRequest:
    """Everything one attempt needs. Model, temperature, limits and timeout come from config.

    `output_json_schema` must be accepted by the provider's strict structured-output mode, and
    `output_schema_name` names it. Instructions and schema are left out of `repr`, so prompts
    never end up in a log. The schema is a mapping, so requests are not hashable.
    """

    model: str
    # None leaves the temperature out of the call, for models that reject the parameter.
    temperature: float | None
    prompt_version: PromptVersion
    instructions: str = field(repr=False)
    page_image: LlmImage
    output_schema_name: str
    output_json_schema: JsonSchema = field(repr=False)
    max_output_tokens: int
    timeout_seconds: float
    # None leaves the effort out of the call, so the model's default applies.
    reasoning_effort: ReasoningEffort | None = None
    # None asks for the answer at once; else it may come this much later, for less money.
    completion_window: CompletionWindow | None = None
    # Text sent beside the image, for stages whose question is more than the image.
    input_text: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        """Reject requests every provider would refuse, before they are sent."""
        if SCHEMA_NAME_PATTERN.fullmatch(self.output_schema_name) is None:
            message = "The output schema name may only contain letters, digits, _ and -."
            raise ValueError(message)
        if self.max_output_tokens <= 0:
            message = "max_output_tokens must be positive."
            raise ValueError(message)
        if self.timeout_seconds <= 0:
            message = "timeout_seconds must be positive."
            raise ValueError(message)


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

    Implementations never retry. They raise a subclass of `LlmCallError`
    (see `app.llm.calls.errors`) when the attempt fails, carrying the tokens it used.
    """

    @property
    def provider(self) -> LlmProvider:
        """The provider this client calls."""
        ...

    async def complete(self, *, request: LlmRequest) -> LlmResponse:
        """Send the request once and return the raw JSON output with its token usage."""
        ...

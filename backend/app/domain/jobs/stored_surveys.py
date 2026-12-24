"""Stored sheet surveys: every paid survey answer is kept, so it is never paid for twice.

See "What is stored" in docs/spec/modules/survey.md. Like `app.domain.jobs.stored_transcriptions`,
the types use plain values, because both `storage` and `llm` need them and neither may import the
other.
"""

from dataclasses import dataclass, field
from datetime import datetime

from app.domain.jobs.content_hash import (
    ContentHash,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
    require_not_empty,
)

FIRST_SCHEMA_VERSION = 1


@dataclass(frozen=True, slots=True, kw_only=True)
class SurveyCacheKey:
    """Everything that decides what the AI answers for a survey. Same key, same stored answer.

    Attributes:
        image_hash: The content hash of the surveyed page image.
        provider: The AI provider, for example `openai`.
        model: The model name sent to the provider.
        temperature: The sampling temperature sent, or None when it was left out of the call.
        prompt_version: The prompt file the instructions came from, e.g. `survey/v1`.
        schema_version: The version of the output schema the answer follows, from 1.
        reasoning_effort: The reasoning effort sent, for example `low`, or None when it was
            left out of the call.
    """

    image_hash: ContentHash
    provider: str
    model: str
    temperature: float | None
    prompt_version: str
    schema_version: int
    reasoning_effort: str | None

    def __post_init__(self) -> None:
        """Reject empty names and a schema version below 1."""
        require_not_empty(field_name="provider", values=self.provider)
        require_not_empty(field_name="model", values=self.model)
        require_not_empty(field_name="prompt_version", values=self.prompt_version)
        require_at_least(
            field_name="schema_version", value=self.schema_version, minimum=FIRST_SCHEMA_VERSION
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SurveyRecord:
    """One stored AI answer for a survey, with what the call cost and when it was made.

    Attributes:
        cache_key: The request that produced the answer.
        output_json: The validated AI output as JSON text. Left out of `repr`, because it holds
            sheet contents, which must never end up in a log.
        called_at: When the answer arrived, with a time zone.
        input_tokens: Input tokens of the successful attempt.
        output_tokens: Output tokens of the successful attempt.
        call_duration_seconds: How long the successful attempt took, from sending the request
            to the answer; None when it was not measured.
    """

    cache_key: SurveyCacheKey
    output_json: str = field(repr=False)
    called_at: datetime
    input_tokens: int
    output_tokens: int
    call_duration_seconds: float | None

    def __post_init__(self) -> None:
        """Reject a time without a time zone, negative token counts and a negative duration."""
        if self.called_at.tzinfo is None:
            message = "called_at must carry a time zone"
            raise InvalidDomainValueError(message)
        require_at_least(field_name="input_tokens", value=self.input_tokens, minimum=0)
        require_at_least(field_name="output_tokens", value=self.output_tokens, minimum=0)
        if self.call_duration_seconds is not None and self.call_duration_seconds < 0:
            message = (
                f"call_duration_seconds must not be negative, got {self.call_duration_seconds}"
            )
            raise InvalidDomainValueError(message)


class SurveyAlreadyStoredError(Exception):
    """A survey was saved under a key that already has one.

    Surveys are looked up before the AI is called, so this means two runs raced for the same
    page. The caller rolls back; the stored answer stays. Not an `OpenScoreError`: it never
    reaches the API, the caller handles it.
    """

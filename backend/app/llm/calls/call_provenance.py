"""Where an AI result came from: recorded with every stored result, for every stage."""

from dataclasses import dataclass
from datetime import datetime

from app.llm.calls.client import (
    LlmProvider,
    PromptVersion,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class LlmCallProvenance:
    """The call that produced a result. Makes results reproducible and costs visible.

    Attributes:
        provider: The AI provider that answered.
        model: The model name sent to the provider.
        prompt_version: The prompt file the instructions came from.
        timestamp: When the answer arrived, in UTC.
        input_tokens: Input tokens of the successful attempt. Failed attempts before it are
            counted in the sheet budget, not here.
        output_tokens: Output tokens of the successful attempt.
        call_duration_seconds: How long the successful attempt took, from sending the request
            to the answer; None for results stored before durations were recorded.
    """

    provider: LlmProvider
    model: str
    prompt_version: PromptVersion
    timestamp: datetime
    input_tokens: int
    output_tokens: int
    # Defaults to None only so the field is an additive change: answers stored before it have no
    # duration. The stage always sets it for a new call.
    call_duration_seconds: float | None = None

    def __post_init__(self) -> None:
        """Reject a timestamp without a time zone, so stored times are never ambiguous."""
        if self.timestamp.tzinfo is None:
            message = "The provenance timestamp must carry a time zone."
            raise ValueError(message)

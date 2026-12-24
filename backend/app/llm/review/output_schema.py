"""What the AI answers about the doubts of one bar.

It follows the OpenAI strict-mode rules named in docs/spec/modules/transcription.md.
Class docstrings and field descriptions end up in the JSON schema the model reads.
"""

from typing import Annotated, Literal

from pydantic import Field

from app.llm.calls.client import (
    JsonSchema,
)
from app.llm.calls.output_model import (
    OutputModel,
)
from app.llm.transcription.schemas.output_schema import (
    PITCH_TEXT_PATTERN,
)

REVIEW_SCHEMA_NAME = "bar_review"


class DoubtVerdictOutput(OutputModel):
    """The answer to one doubt."""

    doubt: Annotated[int, Field(description="The number of the doubt.")]
    choice: Literal["as_read", "fix", "pitch"]
    fix_number: int | None
    pitch: Annotated[str, Field(pattern=PITCH_TEXT_PATTERN.pattern)] | None
    certainty: Literal["sure", "likely", "unsure"]


class BarReviewOutput(OutputModel):
    """The answers to the doubts of one bar."""

    verdicts: tuple[DoubtVerdictOutput, ...]


def bar_review_json_schema() -> JsonSchema:
    """Return the JSON schema of `BarReviewOutput`, as sent to the provider."""
    # Pydantic types the schema as `dict[str, Any]`, but it only emits JSON values.
    return BarReviewOutput.model_json_schema()

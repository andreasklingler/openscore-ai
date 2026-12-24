"""What the AI returns when it adds the marks to notes that were already read.

Only measures with a mark, a tuplet, a direction, a repeat or jump sign or a special bar line are
listed, each named by its place on the page.
It follows the OpenAI strict-mode rules named in docs/spec/modules/transcription.md.

Class docstrings and field descriptions end up in the JSON schema the model reads.
"""

from typing import Annotated

from pydantic import Field

from app.llm.calls.client import (
    JsonSchema,
)
from app.llm.calls.output_model import (
    OutputModel,
)
from app.llm.transcription.schemas.marked_output_schema import (
    DirectionOutput,
    EventMarkOutput,
    RepeatOutput,
    SignsOutput,
    TupletOutput,
)

MARKS_SCHEMA_VERSION = 3
"""Version of this schema, part of the stored-result key."""

MARKS_SCHEMA_NAME = "page_marks"
"""The name the provider shows for the schema."""

PlaceNumber = Annotated[int, Field(ge=1, description="Counted from 1, as in the listed notes.")]


class MarksVoiceOutput(OutputModel):
    """The marks and tuplets on the events of one voice of a measure."""

    voice_number: PlaceNumber
    marks: tuple[EventMarkOutput, ...]
    tuplets: tuple[TupletOutput, ...]


class MarksMeasureOutput(OutputModel):
    """The marks, tuplets, directions and repeat signs of one measure of one staff."""

    system_number: PlaceNumber
    staff_number: PlaceNumber
    measure_number: PlaceNumber
    voices: tuple[MarksVoiceOutput, ...]
    directions: tuple[DirectionOutput, ...]
    repeat: RepeatOutput
    signs: SignsOutput


class MarksPageOutput(OutputModel):
    """Every measure of the page with a mark, a tuplet, a direction or a repeat sign."""

    measures: tuple[MarksMeasureOutput, ...]


def marks_page_json_schema() -> JsonSchema:
    """Return the JSON schema of `MarksPageOutput`, as sent to the provider."""
    # Pydantic types the schema as `dict[str, Any]`, but it only emits JSON values.
    return MarksPageOutput.model_json_schema()

"""What the AI returns when it adds the sung words to notes that were already read.

Only measures with words are listed, each named by its place on the page.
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

LYRICS_SCHEMA_VERSION = 1
"""Version of this schema, part of the stored-result key."""

LYRICS_SCHEMA_NAME = "page_lyrics"
"""The name the provider shows for the schema."""

PlaceNumber = Annotated[int, Field(ge=1, description="Counted from 1, as in the listed notes.")]


class SyllableOutput(OutputModel):
    """One syllable and the event it is sung on."""

    event_number: PlaceNumber
    text: Annotated[str, Field(description="The syllable, with a hyphen where its word goes on.")]


class LyricsMeasureOutput(OutputModel):
    """The syllables of one verse in one measure of one staff."""

    system_number: PlaceNumber
    staff_number: PlaceNumber
    measure_number: PlaceNumber
    voice_numbers: Annotated[
        tuple[PlaceNumber, ...], Field(description="The voices that sing these syllables.")
    ]
    verse_number: Annotated[
        int, Field(ge=1, description="1, or the line of words from the top under the same notes.")
    ]
    syllables: tuple[SyllableOutput, ...]


class LyricsPageOutput(OutputModel):
    """Every measure of the page with sung words."""

    measures: tuple[LyricsMeasureOutput, ...]


def lyrics_page_json_schema() -> JsonSchema:
    """Return the JSON schema of `LyricsPageOutput`, as sent to the provider."""
    # Pydantic types the schema as `dict[str, Any]`, but it only emits JSON values.
    return LyricsPageOutput.model_json_schema()

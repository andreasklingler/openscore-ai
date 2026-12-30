"""What the AI returns for the sung words in the short answer format: lyrics schema 2.

It asks for the same words as `lyrics_output_schema.py`, but writes each syllable as one string
such as `3 Ge-`. `short_lyrics_conversion.py` turns it into a `LyricsPageOutput`. The prompt
that explains the strings is `lyrics/v2`.

Class docstrings end up in the JSON schema the model reads.
"""

from app.llm.calls.client import JsonSchema
from app.llm.calls.output_model import OutputModel

SHORT_LYRICS_SCHEMA_VERSION = 2
"""Version of this schema, part of the stored-result key."""

SHORT_LYRICS_SCHEMA_NAME = "short_page_lyrics"
"""The name the provider shows for the schema."""


class ShortLyricsMeasureOutput(OutputModel):
    """The syllables of one verse in one measure of one staff."""

    place: str
    voices: tuple[int, ...]
    verse: int
    syllables: tuple[str, ...]


class ShortLyricsPageOutput(OutputModel):
    """Every measure of the page with sung words."""

    measures: tuple[ShortLyricsMeasureOutput, ...]


def short_lyrics_page_json_schema() -> JsonSchema:
    """Return the JSON schema of `ShortLyricsPageOutput`, as sent to the provider."""
    # Pydantic types the schema as `dict[str, Any]`, but it only emits JSON values.
    return ShortLyricsPageOutput.model_json_schema()

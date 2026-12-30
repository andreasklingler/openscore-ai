"""What the AI returns for the marks of a page in the short answer format: marks schema 4.

It asks for the same marks as `marks_output_schema.py`, but writes them as short strings such as
`1:staccato+slur_start` instead of one JSON object per mark. `short_marks_conversion.py` turns
it into a `MarksPageOutput`. The prompt that explains the strings is `marks/v4`.

Class docstrings end up in the JSON schema the model reads.
"""

from app.llm.calls.client import JsonSchema
from app.llm.calls.output_model import OutputModel

SHORT_MARKS_SCHEMA_VERSION = 4
"""Version of this schema, part of the stored-result key."""

SHORT_MARKS_SCHEMA_NAME = "short_page_marks"
"""The name the provider shows for the schema."""


class ShortMarksMeasureOutput(OutputModel):
    """The marks, tuplets, directions and signs of one measure of one staff."""

    place: str
    voices: tuple[str, ...]
    directions: tuple[str, ...]
    signs: str


class ShortMarksPageOutput(OutputModel):
    """Every measure of the page with a mark, a tuplet, a direction or a repeat sign."""

    measures: tuple[ShortMarksMeasureOutput, ...]


def short_marks_page_json_schema() -> JsonSchema:
    """Return the JSON schema of `ShortMarksPageOutput`, as sent to the provider."""
    # Pydantic types the schema as `dict[str, Any]`, but it only emits JSON values.
    return ShortMarksPageOutput.model_json_schema()

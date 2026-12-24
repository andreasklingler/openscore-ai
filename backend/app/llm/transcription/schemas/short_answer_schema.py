"""What the AI returns for one page in the short answer format: schema version 8.

It asks for the same reading as `voiced_output_schema.py`, but each voice of a measure is one
string such as `r:4@510,100,529,112 E4:4@541,104,549,128` instead of one JSON object per event.
The answer is several times smaller, so a page costs much less and is read much sooner.
`short_answer_conversion.py` turns it into a `VoicedPageOutput`. The prompt that explains the
strings is `transcription/v6`.

Class docstrings end up in the JSON schema the model reads.
"""

from typing import Self

from pydantic import model_validator

from app.domain.score.basics.signatures import (
    Clef,
)
from app.llm.calls.client import (
    JsonSchema,
)
from app.llm.calls.output_model import (
    OutputModel,
)
from app.llm.transcription.schemas.staff_output_schema import (
    PageMetadataOutput,
    StaffHeaderOutput,
    require_every_staff_position_once,
)

SHORT_SCHEMA_VERSION = 8
"""Version of this schema, part of the stored-result key."""

SHORT_SCHEMA_NAME = "short_page_transcription"
"""The name the provider shows for the schema."""

BOX_NUMBER_COUNT = 4


class ShortMeasureOutput(OutputModel):
    """One measure of one staff."""

    printed_number: str | None
    time_signature: str | None
    key_fifths: int | None
    clef: Clef | None
    multi_measure_rest_count: int | None
    box: tuple[int, ...]
    voices: tuple[str, ...]

    @model_validator(mode="after")
    def _check_box_has_two_corners(self) -> Self:
        """Require the four numbers of a box; the schema cannot ask for a fixed length."""
        if len(self.box) != BOX_NUMBER_COUNT:
            message = "a box is four numbers"
            raise ValueError(message)
        return self


class ShortStaffOutput(StaffHeaderOutput):
    """One staff of one system, with its measures left to right."""

    measures: tuple[ShortMeasureOutput, ...]


class ShortPageOutput(PageMetadataOutput):
    """Every staff of every system on the page."""

    staves: tuple[ShortStaffOutput, ...]

    @model_validator(mode="after")
    def _check_every_staff_position_once_without_gaps(self) -> Self:
        """Reject a staff listed twice, and systems or staves skipped in the numbering."""
        require_every_staff_position_once(staves=self.staves)
        return self


def short_page_json_schema() -> JsonSchema:
    """Return the JSON schema of `ShortPageOutput`, as sent to the provider."""
    # Pydantic types the schema as `dict[str, Any]`, but it only emits JSON values.
    return ShortPageOutput.model_json_schema()

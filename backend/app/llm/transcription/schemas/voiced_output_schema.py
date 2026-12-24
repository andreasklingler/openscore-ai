"""What the AI returns for one page with up to two voices per staff and chords: schema version 4.

It builds on `staff_output_schema.py`: the same staves, but each measure holds its voices,
and a voice's events can be chords. The app reads with it. See the output schema in
docs/spec/modules/transcription.md. It follows the OpenAI strict-mode rules named there.

Class docstrings and field descriptions end up in the JSON schema the model reads.
"""

from collections.abc import Sequence
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from app.domain.score.basics.duration import (
    NoteValue,
)
from app.domain.score.model.events import (
    MINIMUM_NOTES_IN_A_CHORD,
)
from app.domain.shared.validation import (
    require_counted_from_one,
)
from app.llm.calls.client import (
    JsonSchema,
)
from app.llm.calls.output_model import (
    OutputModel,
)
from app.llm.transcription.schemas.output_schema import (
    BoundingBoxOutput,
    Confidence,
    DotCount,
    NoteAlternativeOutput,
    NoteOutput,
    PitchText,
    PrintedMeasureOutput,
    RestOutput,
)
from app.llm.transcription.schemas.staff_output_schema import (
    PageMetadataOutput,
    StaffHeaderOutput,
    require_every_staff_position_once,
)

VOICED_SCHEMA_VERSION = 4
"""Version of this schema. Attached when storing, part of the stored-result key, never asked
from the AI. Any change to these models, or to those they build on, needs a new version."""

VOICED_SCHEMA_NAME = "voiced_page_transcription"
"""The name the provider shows for the schema."""


class StemDirection(StrEnum):
    """Which way the stems of a voice point."""

    UP = "up"
    DOWN = "down"


class ChordNoteOutput(OutputModel):
    """One note head of a chord. The chord gives its note value and dots."""

    pitch: PitchText
    tied_to_next: bool
    box: BoundingBoxOutput
    confidence: Confidence
    alternatives: tuple[NoteAlternativeOutput, ...]


class ChordOutput(OutputModel):
    """Several note heads on one stem, which start and end together."""

    kind: Literal["chord"]
    note_value: NoteValue
    dots: DotCount
    notes: Annotated[tuple[ChordNoteOutput, ...], Field(min_length=MINIMUM_NOTES_IN_A_CHORD)]


type VoicedEventOutput = NoteOutput | RestOutput | ChordOutput


class VoiceOutput(OutputModel):
    """One voice of a staff within one measure."""

    voice_number: Annotated[
        Literal[1, 2],
        Field(description="1 for the only voice or the one with stems up, 2 for stems down."),
    ]
    stem_direction: Annotated[
        StemDirection | None,
        Field(description="Where this voice's stems point, or null if mixed or without stems."),
    ]
    events: tuple[VoicedEventOutput, ...]


class VoicedMeasureOutput(PrintedMeasureOutput):
    """One measure. Signatures and clef only where printed in this measure, otherwise null.

    A multi-measure rest (a thick bar with a number like 3) is one measure here, with one voice
    holding one full-measure rest, and `multi_measure_rest_count` set to its number.
    """

    voices: tuple[VoiceOutput, ...]

    @model_validator(mode="after")
    def _check_voices_are_numbered_from_one(self) -> Self:
        """Reject a voice listed twice, or a second voice without a first; any order is fine."""
        require_voices_numbered_from_one(self.voices)
        return self

    @model_validator(mode="after")
    def _check_multi_measure_rest_holds_one_full_measure_rest(self) -> Self:
        """Reject a multi-measure rest with other events, which would be copied N times."""
        if self.multi_measure_rest_count is not None:
            require_one_full_measure_rest(self.voices)
        return self


def require_voices_numbered_from_one(voices: Sequence[VoiceOutput]) -> None:
    """Require the voice numbers of a measure to be 1, or 1 and 2, in any order.

    Raises:
        InvalidDomainValueError: If a voice is listed twice or voice 1 is missing.
    """
    voice_numbers = sorted(voice.voice_number for voice in voices)
    require_counted_from_one(field_name="voice numbers", numbers=voice_numbers)


def require_one_full_measure_rest(voices: Sequence[VoiceOutput]) -> None:
    """Require the voices of a multi-measure rest to be one voice with one full-measure rest.

    Raises:
        ValueError: If the measure holds anything else.
    """
    match [voice.events for voice in voices]:
        case [(RestOutput(is_full_measure=True),)]:
            return
        case _:
            message = "a multi-measure rest must hold exactly one full-measure rest"
            raise ValueError(message)


class VoicedStaffOutput(StaffHeaderOutput):
    """One staff of one system, with its measures left to right."""

    measures: tuple[VoicedMeasureOutput, ...]


class VoicedPageOutput(PageMetadataOutput):
    """Every staff of every system on the page, with the title, composer and date if printed.

    Each staff of each system is listed once. Systems are numbered from 1 at the top, staves
    from 1 at the top of their system.
    """

    staves: tuple[VoicedStaffOutput, ...]

    @model_validator(mode="after")
    def _check_every_staff_position_once_without_gaps(self) -> Self:
        """Reject a staff listed twice, and systems or staves skipped in the numbering."""
        require_every_staff_position_once(staves=self.staves)
        return self


def voiced_page_json_schema() -> JsonSchema:
    """Return the JSON schema of `VoicedPageOutput`, as sent to the provider."""
    # Pydantic types the schema as `dict[str, Any]`, but it only emits JSON values.
    return VoicedPageOutput.model_json_schema()

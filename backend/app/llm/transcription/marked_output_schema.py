"""What the AI returns for one page with its marks: schema version 5. Not used by the app yet.

It is `voiced_output_schema.py` plus the marks: each voice of a measure lists the marks on its
events (articulations and the ends of slurs and hairpins), and each measure lists its directions
(dynamics, words, rehearsal marks and clef changes). Both point at an event by its number, so
the answer grows only where the page has marks, and the note and rest models stay as they are.
It follows the OpenAI strict-mode rules named in docs/spec/modules/transcription.md.

Class docstrings and field descriptions end up in the JSON schema the model reads.
"""

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from app.domain.score.directions import Dynamic
from app.domain.score.signatures import Clef
from app.llm.client import JsonSchema, PromptVersion
from app.llm.output_model import OutputModel
from app.llm.transcription.output_schema import PrintedMeasureOutput
from app.llm.transcription.staff_output_schema import (
    PageMetadataOutput,
    StaffHeaderOutput,
    require_every_staff_position_once,
)
from app.llm.transcription.voiced_output_schema import (
    VoiceOutput,
    require_one_full_measure_rest,
    require_voices_numbered_from_one,
)

MARKED_SCHEMA_VERSION = 5
"""Version of this schema, part of the stored-result key once the app reads with it."""

MARKED_SCHEMA_NAME = "marked_page_transcription"
"""The name the provider shows for the schema."""

MARKED_PROMPT_VERSION = PromptVersion("transcription/v5")
"""The prompt that goes with this schema."""

FIRST_EVENT_NUMBER = 1

EventNumber = Annotated[
    int,
    Field(
        ge=FIRST_EVENT_NUMBER,
        description="The event in this voice's `events`, 1 for the first one.",
    ),
]
DirectionEventNumber = Annotated[
    int,
    Field(
        ge=FIRST_EVENT_NUMBER,
        description="The event of voice 1 it stands at, above or below; 1 for the first one.",
    ),
]


class MarkKind(StrEnum):
    """A mark on a note or chord, or one end of a slur or hairpin."""

    ACCENT = "accent"
    STACCATO = "staccato"
    TENUTO = "tenuto"
    MARCATO = "marcato"
    FERMATA = "fermata"
    BREATH_MARK = "breath_mark"
    SLUR_START = "slur_start"
    SLUR_END = "slur_end"
    CRESCENDO_START = "crescendo_start"
    DIMINUENDO_START = "diminuendo_start"
    HAIRPIN_END = "hairpin_end"


class EventMarkOutput(OutputModel):
    """One mark on one event."""

    event_number: EventNumber
    mark: MarkKind


class MarkedVoiceOutput(VoiceOutput):
    """One voice of a staff within one measure, with the marks on its events."""

    marks: tuple[EventMarkOutput, ...]


class DynamicOutput(OutputModel):
    """A dynamic such as mf."""

    kind: Literal["dynamic"]
    event_number: DirectionEventNumber
    dynamic: Dynamic


class WordsOutput(OutputModel):
    """Tempo or expression words, exactly as written."""

    kind: Literal["words"]
    event_number: DirectionEventNumber
    text: Annotated[str, Field(min_length=1)]


class RehearsalMarkOutput(OutputModel):
    """A rehearsal letter or number, usually in a box or circle."""

    kind: Literal["rehearsal"]
    event_number: DirectionEventNumber
    text: Annotated[str, Field(min_length=1)]


class ClefChangeOutput(OutputModel):
    """A new clef inside the measure, not at its start."""

    kind: Literal["clef_change"]
    event_number: Annotated[
        int,
        Field(
            ge=FIRST_EVENT_NUMBER + 1,
            description="The first event of voice 1 that is read in the new clef.",
        ),
    ]
    clef: Clef


type DirectionOutput = DynamicOutput | WordsOutput | RehearsalMarkOutput | ClefChangeOutput


class MarkedMeasureOutput(PrintedMeasureOutput):
    """One measure. Signatures and clef only where printed in this measure, otherwise null.

    A multi-measure rest (a thick bar with a number like 3) is one measure here, with one voice
    holding one full-measure rest, and `multi_measure_rest_count` set to its number.
    """

    voices: tuple[MarkedVoiceOutput, ...]
    directions: tuple[DirectionOutput, ...]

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


class MarkedStaffOutput(StaffHeaderOutput):
    """One staff of one system, with its measures left to right."""

    measures: tuple[MarkedMeasureOutput, ...]


class MarkedPageOutput(PageMetadataOutput):
    """Every staff of every system on the page, with the title, composer and date if printed.

    Each staff of each system is listed once. Systems are numbered from 1 at the top, staves
    from 1 at the top of their system.
    """

    staves: tuple[MarkedStaffOutput, ...]

    @model_validator(mode="after")
    def _check_every_staff_position_once_without_gaps(self) -> Self:
        """Reject a staff listed twice, and systems or staves skipped in the numbering."""
        require_every_staff_position_once(staves=self.staves)
        return self


def marked_page_json_schema() -> JsonSchema:
    """Return the JSON schema of `MarkedPageOutput`, as sent to the provider."""
    # Pydantic types the schema as `dict[str, Any]`, but it only emits JSON values.
    return MarkedPageOutput.model_json_schema()

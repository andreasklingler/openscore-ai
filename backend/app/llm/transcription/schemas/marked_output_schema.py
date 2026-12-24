"""A page of notes with its marks: schema version 7.

It is `voiced_output_schema.py` plus the marks: each voice of a measure lists the marks on its
events (articulations and the ends of slurs and hairpins) and its tuplets, and each measure lists
its directions (dynamics, words, rehearsal marks and clef changes), its repeat signs, its closing
bar line and its jump signs. Marks,
tuplets and directions point at an event by its number.
No call asks for a whole page in this shape: it is put together from the notes and the marks
(`marks_merge.py`), and the marks answer reuses its mark and direction models.

Class docstrings and field descriptions end up in the JSON schema the model reads.
"""

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from app.domain.score.basics.signatures import (
    Clef,
)
from app.domain.score.marks.closing_bar_line import (
    ClosingBarLine,
)
from app.domain.score.marks.directions import (
    Dynamic,
)
from app.domain.score.marks.jumps import (
    JumpInstruction,
)
from app.llm.calls.output_model import (
    OutputModel,
)
from app.llm.transcription.schemas.output_schema import (
    PrintedMeasureOutput,
)
from app.llm.transcription.schemas.staff_output_schema import (
    PageMetadataOutput,
    StaffHeaderOutput,
    require_every_staff_position_once,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    VoiceOutput,
    require_one_full_measure_rest,
    require_voices_numbered_from_one,
)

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


class TupletOutput(OutputModel):
    """A group of notes and rests under a tuplet number, for example a triplet."""

    first_event_number: EventNumber
    last_event_number: EventNumber
    actual_notes: Annotated[
        int, Field(ge=1, description="The number written at the group, 3 for a triplet.")
    ]
    normal_notes: Annotated[
        int,
        Field(ge=1, description="How many notes of that value the group lasts, 2 for a triplet."),
    ]


class MarkedVoiceOutput(VoiceOutput):
    """One voice of a staff within one measure, with the marks and tuplets on its events."""

    marks: tuple[EventMarkOutput, ...]
    tuplets: tuple[TupletOutput, ...]


class RepeatOutput(OutputModel):
    """The repeat signs and ending bracket of one measure."""

    starts_repeat: Annotated[
        bool, Field(description="A repeat sign stands at the left bar line of the measure.")
    ]
    ends_repeat: Annotated[
        bool, Field(description="A repeat sign stands at the right bar line of the measure.")
    ]
    ending_numbers: Annotated[
        tuple[int, ...],
        Field(description="The numbers of the ending bracket over the measure, else empty."),
    ]


NO_REPEAT_OUTPUT = RepeatOutput(starts_repeat=False, ends_repeat=False, ending_numbers=())


class SignsOutput(OutputModel):
    """The bar line that closes a measure and the signs and instructions that make music jump."""

    closing_bar_line: Annotated[
        ClosingBarLine | None,
        Field(description="A double or final bar line at the right of the measure, else null."),
    ]
    has_segno: Annotated[bool, Field(description="A segno sign stands at the measure's start.")]
    starts_coda: Annotated[bool, Field(description="The coda section starts here.")]
    leaves_for_coda: Annotated[bool, Field(description='"To Coda" stands at this measure.')]
    ends_at_fine: Annotated[bool, Field(description='"Fine" stands at this measure.')]
    jump: Annotated[
        JumpInstruction | None,
        Field(description="A D.C. or D.S. instruction at this measure, else null."),
    ]


NO_SIGNS_OUTPUT = SignsOutput(
    closing_bar_line=None,
    has_segno=False,
    starts_coda=False,
    leaves_for_coda=False,
    ends_at_fine=False,
    jump=None,
)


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
    repeat: RepeatOutput
    signs: SignsOutput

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

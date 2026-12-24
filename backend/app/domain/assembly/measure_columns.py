"""Measure columns of a page with several staves, and the empty measures that fill their gaps.

A measure column is what all staves of a system play at the same time. Columns are numbered
over the whole page, so ids line up across parts: `P2-pg3-m5` and `P1-pg3-m5` are in the same
column. Page conversion pads a staff that is too short, assembly a part that has no staff in a
system; both build the same kind of empty measure here. Pure domain code without I/O.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.score.basics.element_id import (
    ElementId,
    element_id_from_text,
)
from app.domain.score.basics.provenance import (
    FIRST_PAGE_NUMBER,
    FIRST_SYSTEM_NUMBER,
    BoundingBox,
    Provenance,
    ProvenanceOrigin,
)
from app.domain.score.basics.signatures import (
    KeySignature,
    TimeSignature,
)
from app.domain.score.marks.closing_bar_line import (
    ClosingBarLine,
)
from app.domain.score.marks.jumps import (
    NO_JUMP_MARKS,
    JumpMarks,
)
from app.domain.score.marks.repeats import (
    NO_REPEAT_MARKS,
    RepeatMarks,
)
from app.domain.score.model.events import (
    Rest,
)
from app.domain.score.model.measure import (
    FIRST_VOICE_NUMBER,
    Voice,
)
from app.domain.shared.validation import (
    require_at_least,
)
from app.domain.sheet.pages import (
    PageMeasure,
)

FIRST_COLUMN_NUMBER = 1

PADDED_MEASURE_CONFIDENCE = 0.0
"""Nothing was read for a padded measure, so nothing about it is sure."""


@dataclass(frozen=True, slots=True, kw_only=True)
class MeasureColumn:
    """The place of a measure column on the sheet.

    Attributes:
        page_number: The page in the uploaded PDF, counted from 1.
        system_number: The system on the page, counted from 1 from the top.
        column_number: The column on the page, counted from 1 over all its systems.
    """

    page_number: int
    system_number: int
    column_number: int

    def __post_init__(self) -> None:
        """Check that all numbers are counted from 1."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )
        require_at_least(
            field_name="system_number", value=self.system_number, minimum=FIRST_SYSTEM_NUMBER
        )
        require_at_least(
            field_name="column_number", value=self.column_number, minimum=FIRST_COLUMN_NUMBER
        )


def measure_id_in_column(*, part_id: ElementId, measure_column: MeasureColumn) -> ElementId:
    """Return the id of a part's measure in a column, e.g. `P2-pg3-m5`.

    Args:
        part_id: The part the measure belongs to.
        measure_column: The column the measure is in.
    """
    return element_id_from_text(
        f"{part_id}-pg{measure_column.page_number}-m{measure_column.column_number}"
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class RestingMeasure:
    """What the measure of a left-out part is built from.

    Attributes:
        element_id: The id of the part's measure.
        provenance: The place to show, with origin `implied_by_layout`.
        printed_time_signature: The time signature printed in the column on another staff.
        printed_key_signature: The key signature printed in the column on another staff.
        repeat_marks: The repeat signs of the column, which hold for the resting part too.
        closing_bar_line: The double or final bar line of the column.
        jump_marks: The D.C., D.S., Fine, segno and coda signs of the column.
    """

    element_id: ElementId
    provenance: Provenance
    printed_time_signature: TimeSignature | None = None
    printed_key_signature: KeySignature | None = None
    repeat_marks: RepeatMarks = NO_REPEAT_MARKS
    closing_bar_line: ClosingBarLine | None = None
    jump_marks: JumpMarks = NO_JUMP_MARKS


def resting_page_measure(
    *, resting_measure: RestingMeasure, voices_by_staff: Mapping[int, int]
) -> PageMeasure:
    """Build the measure of a part that a system leaves out: a full-measure rest per staff.

    Args:
        resting_measure: The measure's id, place and signatures.
        voices_by_staff: Per staff number of the part, the voice number of its rest.
    """
    voices = tuple(
        Voice(
            voice_number=voice_number,
            staff_number=staff_number,
            events=(
                Rest(
                    element_id=element_id_from_text(
                        f"{resting_measure.element_id}-v{voice_number}-e1"
                    ),
                    duration=Duration(note_value=NoteValue.WHOLE, dots=0),
                    is_full_measure=True,
                    provenance=resting_measure.provenance,
                ),
            ),
        )
        for staff_number, voice_number in sorted(voices_by_staff.items())
    )
    return PageMeasure(
        element_id=resting_measure.element_id,
        printed_time_signature=resting_measure.printed_time_signature,
        printed_key_signature=resting_measure.printed_key_signature,
        voices=voices,
        repeat_marks=resting_measure.repeat_marks,
        closing_bar_line=resting_measure.closing_bar_line,
        jump_marks=resting_measure.jump_marks,
        provenance=resting_measure.provenance,
    )


def padded_page_measure(
    *, part_id: ElementId, measure_column: MeasureColumn, bounding_box: BoundingBox
) -> PageMeasure:
    """Build the empty measure of a part in a column where nothing was read for it.

    It holds voice 1 without events, and its provenance says it was padded, so a check can
    flag it.

    Args:
        part_id: The part the measure belongs to.
        measure_column: The column the measure fills.
        bounding_box: The place on the page to show for the measure.
    """
    provenance = Provenance(
        page_number=measure_column.page_number,
        bounding_box=bounding_box,
        confidence=PADDED_MEASURE_CONFIDENCE,
        system_number=measure_column.system_number,
        origin=ProvenanceOrigin.PADDED,
    )
    empty_voice = Voice(voice_number=FIRST_VOICE_NUMBER, events=())
    return PageMeasure(
        element_id=measure_id_in_column(part_id=part_id, measure_column=measure_column),
        voices=(empty_voice,),
        provenance=provenance,
    )

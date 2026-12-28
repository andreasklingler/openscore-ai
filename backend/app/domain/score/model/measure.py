"""Measures and the voices inside them."""

from dataclasses import dataclass
from itertools import chain

from app.domain.score.basics.element_id import ElementId, require_valid_element_id
from app.domain.score.basics.provenance import Provenance
from app.domain.score.basics.score_position import FIRST_MEASURE_INDEX
from app.domain.score.basics.signatures import (
    FIRST_STAFF_NUMBER,
    KeySignature,
    StaffClef,
    TimeSignature,
)
from app.domain.score.marks.closing_bar_line import ClosingBarLine
from app.domain.score.marks.directions import Direction
from app.domain.score.marks.jumps import NO_JUMP_MARKS, JumpMarks
from app.domain.score.marks.repeats import NO_REPEAT_MARKS, RepeatMarks
from app.domain.score.model.events import Event, Note, Rest, notes_and_rests_of_event
from app.domain.shared.validation import require_at_least, require_not_empty, require_unique

FIRST_VOICE_NUMBER = 1


@dataclass(frozen=True, slots=True, kw_only=True)
class Voice:
    """One line of events inside one measure.

    A voice line across measures is all voices of one part with the same `voice_number`.

    Attributes:
        voice_number: The voice line this voice belongs to, counted from 1.
        staff_number: The staff the voice is written on, counted from 1.
        events: The notes and rests in time order. Empty if nothing was read.
        events_as_read: What was read, where the bar did not add up and was corrected
            automatically; `None` for a voice nothing was corrected in.
    """

    voice_number: int
    staff_number: int = FIRST_STAFF_NUMBER
    events: tuple[Event, ...]
    events_as_read: tuple[Event, ...] | None = None

    def __post_init__(self) -> None:
        """Check that voice and staff numbers are counted from 1."""
        require_at_least(
            field_name="voice_number", value=self.voice_number, minimum=FIRST_VOICE_NUMBER
        )
        require_at_least(
            field_name="staff_number", value=self.staff_number, minimum=FIRST_STAFF_NUMBER
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class MeasureContentsToCheck:
    """The fields of a measure that `Measure` and `PageMeasure` check the same way.

    Attributes:
        element_id: The measure's id.
        voices: The measure's voices.
        printed_clefs: The measure's printed clefs.
    """

    element_id: ElementId
    voices: tuple[Voice, ...]
    printed_clefs: tuple[StaffClef, ...]


def check_measure_contents(contents: MeasureContentsToCheck) -> None:
    """Check the invariants that `Measure` and `PageMeasure` share.

    Args:
        contents: The fields to check:
            a well-formed element id, at least one voice, distinct voice numbers and at most
            one printed clef per staff.

    Raises:
        InvalidDomainValueError: If an invariant is broken.
    """
    require_valid_element_id(contents.element_id)
    require_not_empty(field_name="voices", values=contents.voices)
    voice_numbers = [voice.voice_number for voice in contents.voices]
    require_unique(field_name="voice numbers", values=voice_numbers)
    clef_staff_numbers = [staff_clef.staff_number for staff_clef in contents.printed_clefs]
    require_unique(field_name="staff numbers of printed clefs", values=clef_staff_numbers)


@dataclass(frozen=True, slots=True, kw_only=True)
class Measure:
    """One measure of a part, placed in the score.

    Signatures are stored only where they are printed in this measure. The signature in force
    at a measure is a derived view, so what the sheet says stays apart from what we infer.

    Attributes:
        element_id: Stable id, unique within the score, e.g. `P1-pg3-m2`.
        index: Running position in the part, from 0, the same across all parts. Positions in
            time always use the index.
        printed_number: The measure number printed on the sheet, if any (sheets print `12a`).
        printed_time_signature: The time signature printed in this measure, if any.
        printed_key_signature: The key signature printed in this measure, if any.
        printed_clefs: The clefs printed in this measure, at most one per staff.
        voices: The voices of this measure, at least one.
        directions: Dynamics, words, rehearsal marks and clef changes placed in this measure.
        repeat_marks: Repeat signs at its bar lines and the ending it belongs to.
        closing_bar_line: The double or final bar line at its right, or None for a single one.
        jump_marks: Its D.C., D.S., Fine, segno and coda signs.
        provenance: Where the measure was read and how sure the AI was.
    """

    element_id: ElementId
    index: int
    printed_number: str | None = None
    printed_time_signature: TimeSignature | None = None
    printed_key_signature: KeySignature | None = None
    printed_clefs: tuple[StaffClef, ...] = ()
    voices: tuple[Voice, ...]
    directions: tuple[Direction, ...] = ()
    repeat_marks: RepeatMarks = NO_REPEAT_MARKS
    closing_bar_line: ClosingBarLine | None = None
    jump_marks: JumpMarks = NO_JUMP_MARKS
    provenance: Provenance

    def __post_init__(self) -> None:
        """Check the index, the element id, the voices and the printed clefs."""
        require_at_least(field_name="index", value=self.index, minimum=FIRST_MEASURE_INDEX)
        contents = MeasureContentsToCheck(
            element_id=self.element_id, voices=self.voices, printed_clefs=self.printed_clefs
        )
        check_measure_contents(contents)


def events_of_measure(measure: Measure) -> tuple[Event, ...]:
    """Every event of a measure, voice by voice."""
    return tuple(chain.from_iterable(voice.events for voice in measure.voices))


def notes_and_rests_of_measure(measure: Measure) -> tuple[Note | Rest, ...]:
    """Every note and rest of a measure, the notes of chords one by one."""
    return tuple(
        chain.from_iterable(notes_and_rests_of_event(event) for event in events_of_measure(measure))
    )

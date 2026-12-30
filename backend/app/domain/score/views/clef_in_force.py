"""The clef at a time within a measure, and every note of a part with the clef it stands under."""

from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction

from app.domain.score.basics.signatures import Clef, KeySignature
from app.domain.score.marks.directions import ClefChange
from app.domain.score.model.events import Note, notes_of_event
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Part, Score
from app.domain.score.views.effective_signatures import effective_signatures
from app.domain.score.views.timed_events import TimedEvent, timed_events


@dataclass(frozen=True, slots=True, kw_only=True)
class MeasureClefs:
    """The clefs of one staff in one measure.

    Attributes:
        starting_clef: The clef at the start of the measure, `None` while none was printed.
        clef_changes: The clef changes inside the measure, in time order.
    """

    starting_clef: Clef | None
    clef_changes: tuple[ClefChange, ...]

    def clef_at(self, offset: Fraction) -> Clef | None:
        """The clef in force at a time from the start of the measure."""
        clef = self.starting_clef
        for clef_change in self.clef_changes:
            if clef_change.place.offset <= offset:
                clef = clef_change.clef
        return clef


def measure_clefs(
    *, measure: Measure, staff_number: int, starting_clef: Clef | None
) -> MeasureClefs:
    """Collect the clefs of one staff of a measure.

    Args:
        measure: The measure with its directions.
        staff_number: The staff within the part, counted from 1.
        starting_clef: The clef in force at the start of the measure on that staff.
    """
    clef_changes = [
        direction
        for direction in measure.directions
        if isinstance(direction, ClefChange) and direction.place.staff_number == staff_number
    ]
    ordered_changes = tuple(sorted(clef_changes, key=lambda change: change.place.offset))
    return MeasureClefs(starting_clef=starting_clef, clef_changes=ordered_changes)


@dataclass(frozen=True, slots=True, kw_only=True)
class NoteWithClef:
    """A note with what tells where it sits on its staff.

    Attributes:
        timed_note: The note's event, placed in time.
        note: The note itself; one of several if the event is a chord.
        clef: The clef in force on the note's staff.
        key_signature: The key signature in force, if any.
    """

    timed_note: TimedEvent
    note: Note
    clef: Clef
    key_signature: KeySignature | None


def notes_of_score_with_clefs(score: Score) -> Iterator[NoteWithClef]:
    """Every note of a score that has a clef in force, part by part."""
    for part in score.parts:
        yield from notes_with_clefs(part)


def notes_with_clefs(part: Part) -> Iterator[NoteWithClef]:
    """Every note of a part that has a clef in force."""
    signatures_per_measure = effective_signatures(part)
    for voice_line in timed_events(part):
        for voice_in_measure in voice_line.measures:
            signatures = signatures_per_measure[voice_in_measure.measure_index]
            clefs = measure_clefs(
                measure=part.measures[voice_in_measure.measure_index],
                staff_number=voice_in_measure.staff_number,
                starting_clef=signatures.clef_on_staff(voice_in_measure.staff_number),
            )
            for timed_event in voice_in_measure.events:
                clef = clefs.clef_at(timed_event.position.offset)
                if clef is None:
                    continue
                for note in notes_of_event(timed_event.event):
                    yield NoteWithClef(
                        timed_note=timed_event,
                        note=note,
                        clef=clef,
                        key_signature=signatures.key_signature,
                    )

"""Which misreadings of one writer the user keeps correcting.

A misreading is a note in a bar the user settled that now sits one or two lines or spaces from
where it was first read. That includes what the AI changed there and the user kept. Every note
head counts, so tied notes moved together count one each.

Its kind is where the note really sits and how far off it was read. The clef does not matter:
the handwriting that causes the mistake looks the same under every clef.
"""

from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from app.domain.review.model.edits.note_edit_types import ReplaceEvent
from app.domain.review.model.records.recorded_decisions import RecordedDecision
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch
from app.domain.score.instruments.staff_position import staff_position
from app.domain.score.model.score import Score
from app.domain.score.views.clef_in_force import NoteWithClef, notes_with_clefs

LARGEST_MISREAD_STEPS = 2
"""A note moved further was rewritten rather than misread."""

CORRECTIONS_THAT_MAKE_A_HABIT = 3


@dataclass(frozen=True, slots=True, kw_only=True, order=True)
class MisreadKind:
    """One kind of misreading.

    Attributes:
        written_position: The staff position where the note really sits.
        steps: How many positions too high it was read; negative for too low.
    """

    written_position: int
    steps: int

    @property
    def read_position(self) -> int:
        """The staff position such a note is read at."""
        return self.written_position + self.steps


@dataclass(frozen=True, slots=True, kw_only=True)
class CorrectedPiece:
    """A piece with what the user changed in it.

    Attributes:
        first_reading: The score as it was read.
        latest: The score with every change.
        accepted_decisions: The user's corrections and accepted fixes.
    """

    first_reading: Score
    latest: Score
    accepted_decisions: tuple[RecordedDecision, ...]


def misreads_of_piece(piece: CorrectedPiece) -> tuple[MisreadKind, ...]:
    """One entry for every misread note of the piece."""
    replaced_ids = _replaced_element_ids(piece.accepted_decisions)
    read_pitches = _pitches_by_id(piece.first_reading)
    misreads: list[MisreadKind] = []
    for note_with_clef in _notes_of_score(piece.latest):
        element_id = note_with_clef.note.element_id
        is_replaced_note = element_id in replaced_ids and element_id in read_pitches
        if not is_replaced_note:
            continue
        clef = note_with_clef.clef
        written_position = staff_position(pitch=note_with_clef.note.pitch, clef=clef)
        read_position = staff_position(pitch=read_pitches[element_id], clef=clef)
        steps = read_position - written_position
        if 0 < abs(steps) <= LARGEST_MISREAD_STEPS:
            misreads.append(MisreadKind(written_position=written_position, steps=steps))
    return tuple(misreads)


def habits_among(misreads: Iterable[MisreadKind]) -> frozenset[MisreadKind]:
    """The kinds corrected often enough to look out for."""
    counts = Counter(misreads)
    return frozenset(
        kind for kind, count in counts.items() if count >= CORRECTIONS_THAT_MAKE_A_HABIT
    )


def _replaced_element_ids(decisions: tuple[RecordedDecision, ...]) -> frozenset[ElementId]:
    replaced_ids: set[ElementId] = set()
    for decision in decisions:
        for edit in decision.accepted_edits:
            if isinstance(edit, ReplaceEvent):
                replaced_ids.add(edit.element_id)
    return frozenset(replaced_ids)


def _notes_of_score(score: Score) -> Iterator[NoteWithClef]:
    for part in score.parts:
        yield from notes_with_clefs(part)


def _pitches_by_id(score: Score) -> dict[ElementId, Pitch]:
    return {
        note_with_clef.note.element_id: note_with_clef.note.pitch
        for note_with_clef in _notes_of_score(score)
    }

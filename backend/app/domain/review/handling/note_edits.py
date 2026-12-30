"""The edits one change of the user to a note or rest stands for.

Ties and chords make a change of one note touch others too.
"""

from collections.abc import Iterator
from itertools import chain

from app.domain.review.model.edits.note_edit_types import (
    RemoveChordNote,
    RemoveEvent,
    RemoveTie,
    ReplaceEvent,
)
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.records.recorded_decisions import (
    RecordedDecision,
    sheet_mistake_element_ids,
)
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch
from app.domain.score.basics.provenance import EventReading, NoteReading
from app.domain.score.model.events import Note, Rest, notes_and_rests_of_event, reading_of
from app.domain.score.model.measure import notes_and_rests_of_measure
from app.domain.score.model.score import Score, events_now_and_as_read
from app.domain.score.views.spanners_at import chord_ids_of
from app.domain.score.views.tie_chains import ids_tied_into, links_of_score, tied_with


def replacement_edits(
    *, score: Score, element_id: ElementId, replacement: EventReading
) -> tuple[ScoreEdit, ...]:
    """Tied notes are one sound: a new pitch goes to all of them.

    The edit of the note itself comes last.
    """
    own_edit = ReplaceEvent(element_id=element_id, replacement=replacement)
    shown = reading_of(_element_of(score=score, element_id=element_id))
    pitch = _new_pitch(shown=shown, replacement=replacement)
    if pitch is None:
        return (own_edit,)
    tied_ids = _ids_still_tied(score=score, element_id=element_id, replacement=replacement)
    tied_edits = tuple(
        _pitch_edit(score=score, element_id=tied_id, pitch=pitch) for tied_id in tied_ids
    )
    return (*tied_edits, own_edit)


def _new_pitch(*, shown: EventReading, replacement: EventReading) -> Pitch | None:
    """The pitch a note changes to; None if it stays, or one of the two is a rest."""
    if isinstance(shown, NoteReading) and isinstance(replacement, NoteReading):
        return replacement.pitch if replacement.pitch != shown.pitch else None
    return None


def _ids_still_tied(
    *, score: Score, element_id: ElementId, replacement: EventReading
) -> tuple[ElementId, ...]:
    """The same change may remove the note's tie; the notes after it then stay as they are."""
    removes_own_tie = isinstance(replacement, NoteReading) and not replacement.tied_to_next
    links = tuple(links_of_score(score))
    if removes_own_tie:
        links = tuple(link for link in links if link.from_id != element_id)
    return tied_with(links=links, element_id=element_id)


def removal_edits(*, score: Score, element_id: ElementId) -> tuple[ScoreEdit, ...]:
    """A tie into the removed note goes with it; of a chord only the one note goes.

    The removal comes last.
    """
    untied = tuple(
        RemoveTie(element_id=tied_id)
        for tied_id in ids_tied_into(score=score, element_id=element_id)
    )
    if is_chord_note(score=score, element_id=element_id):
        return (*untied, RemoveChordNote(element_id=element_id))
    return (*untied, RemoveEvent(element_id=element_id))


def first_unused_id(
    *, score: Score, decisions: tuple[RecordedDecision, ...], candidates: Iterator[ElementId]
) -> ElementId:
    """The first candidate that no note or rest of the saved score had."""
    # A mark of a removed note must not pass on to a new one.
    used_ids = set(sheet_mistake_element_ids(decisions))
    for part in score.parts:
        for event in events_now_and_as_read(part.measures):
            used_ids.update(element.element_id for element in notes_and_rests_of_event(event))
    return next(candidate for candidate in candidates if candidate not in used_ids)


def can_take_chord_note(*, score: Score, element_id: ElementId, pitch: Pitch) -> bool:
    """Whether a note is there whose chord does not have the pitch yet; a rest takes none."""
    chord_ids = frozenset[ElementId]()
    for part in score.parts:
        chord_ids |= chord_ids_of(part=part, element_id=element_id)
    notes = [_element_of(score=score, element_id=each) for each in chord_ids]
    pitches = [note.pitch for note in notes if isinstance(note, Note)]
    is_a_note = bool(pitches)
    has_pitch_already = pitch in pitches
    return is_a_note and not has_pitch_already


def is_chord_note(*, score: Score, element_id: ElementId) -> bool:
    """Whether the note is one of several that sound together on one stem."""
    return any(len(chord_ids_of(part=part, element_id=element_id)) > 1 for part in score.parts)


def stands_alone(*, score: Score, element_id: ElementId) -> bool:
    """Whether the note or rest is there and no chord."""
    return any(len(chord_ids_of(part=part, element_id=element_id)) == 1 for part in score.parts)


def _pitch_edit(*, score: Score, element_id: ElementId, pitch: Pitch) -> ReplaceEvent:
    """The tied note keeps its own length and tie."""
    note = _element_of(score=score, element_id=element_id)
    tied_to_next = isinstance(note, Note) and note.tied_to_next
    reading = NoteReading(pitch=pitch, duration=note.duration, tied_to_next=tied_to_next)
    return ReplaceEvent(element_id=element_id, replacement=reading)


def _element_of(*, score: Score, element_id: ElementId) -> Note | Rest:
    measures = chain.from_iterable(part.measures for part in score.parts)
    elements = chain.from_iterable(map(notes_and_rests_of_measure, measures))
    return next(element for element in elements if element.element_id == element_id)

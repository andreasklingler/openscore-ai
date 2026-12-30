"""The notes of a voice line in the order they are sung; a chord is sung once."""

from collections.abc import Iterator
from dataclasses import dataclass

from app.domain.score.basics.element_id import ElementId
from app.domain.score.model.events import Event, Note, notes_and_rests_of_event
from app.domain.score.views.timed_events import TimedVoiceLine


@dataclass(frozen=True, slots=True, kw_only=True)
class SungNote:
    """A note, or a chord, whose notes all carry the same words."""

    note: Note
    """The note that stands for it."""
    element_ids: frozenset[ElementId]
    measure_index: int


def sung_notes_of_line(voice_line: TimedVoiceLine) -> Iterator[SungNote]:
    """Every note and chord of the line, first to last."""
    for voice in voice_line.measures:
        for timed_event in voice.events:
            yield from _sung_note_of(event=timed_event.event, measure_index=voice.measure_index)


def _sung_note_of(*, event: Event, measure_index: int) -> Iterator[SungNote]:
    elements = notes_and_rests_of_event(event)
    notes = [element for element in elements if isinstance(element, Note)]
    if not notes:
        return
    note_with_words = next((note for note in notes if note.lyrics), notes[0])
    element_ids = frozenset(note.element_id for note in notes)
    yield SungNote(note=note_with_words, element_ids=element_ids, measure_index=measure_index)

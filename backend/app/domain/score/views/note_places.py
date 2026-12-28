"""Where each note and rest of a score is on the uploaded pages, and what it says.

A note or rest has a place only if it was read from the full score: one added to fill a bar, or
taken from a part sheet, is nowhere on the score pages.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from fractions import Fraction

from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Step
from app.domain.score.basics.provenance import (
    MAIN_SOURCE_NUMBER,
    BoundingBox,
    EventReading,
    ProvenanceOrigin,
)
from app.domain.score.instruments.staff_position import alteration_in_key
from app.domain.score.model.events import Chord, Note, Rest, notes_and_rests_of_event, reading_of
from app.domain.score.model.score import Part, Score
from app.domain.score.views.effective_signatures import effective_signatures
from app.domain.score.views.timed_events import TimedEvent, TimedVoiceLine, timed_events


@dataclass(frozen=True, slots=True, kw_only=True)
class NotePlace:
    """Where one note or rest is on a page of the uploaded sheet, and what it says.

    Attributes:
        element_id: The note or rest.
        page_number: The page of the sheet, counted from 1.
        bar_box: Its bar of its part on that page.
        note_box: The note or rest itself on that page.
        reading: What the note or rest says.
        staff_bar_id: The bar of one staff it is in; accidentals hold within it.
        onset: When it starts, as a fraction of a whole note from the start of the bar.
        is_in_chord: Whether it is one note of a chord.
        is_tied: Whether a tie starts or ends on it.
        is_tied_over_bar_line: Whether a tie from the bar before ends on it; its accidental
            then holds for it alone.
        key_alterations: What the key signature in force does to each step.
    """

    element_id: ElementId
    page_number: int
    bar_box: BoundingBox
    note_box: BoundingBox
    reading: EventReading
    staff_bar_id: str
    onset: Fraction
    is_in_chord: bool
    is_tied: bool
    is_tied_over_bar_line: bool
    key_alterations: Mapping[Step, int]


@dataclass(frozen=True, slots=True, kw_only=True)
class _PlacedEvent:
    """An event and the staff it is written on."""

    timed_event: TimedEvent
    staff_number: int


def places_of_notes(score: Score) -> Iterator[NotePlace]:
    """A note or rest has a place only if it was read from the full score."""
    for part in score.parts:
        yield from _places_in_part(part)


def _places_in_part(part: Part) -> Iterator[NotePlace]:
    voice_lines = timed_events(part)
    tie_end_ids = _ids_where_a_tie_ends(voice_lines)
    signatures = effective_signatures(part)
    for placed in _placed_events(voice_lines):
        measure_index = placed.timed_event.position.measure_index
        measure = part.measures[measure_index]
        key_signature = signatures[measure_index].key_signature
        for element in notes_and_rests_of_event(placed.timed_event.event):
            if not _was_read_from_full_score(element):
                continue
            yield NotePlace(
                element_id=element.element_id,
                page_number=element.provenance.page_number,
                bar_box=measure.provenance.bounding_box,
                note_box=element.provenance.bounding_box,
                reading=reading_of(element),
                staff_bar_id=f"{measure.element_id}-s{placed.staff_number}",
                onset=placed.timed_event.position.offset,
                is_in_chord=isinstance(placed.timed_event.event, Chord),
                is_tied=_has_tie(element=element, tie_end_ids=tie_end_ids),
                is_tied_over_bar_line=(
                    placed.timed_event.position.offset == 0 and element.element_id in tie_end_ids
                ),
                key_alterations={
                    step: alteration_in_key(step=step, key_signature=key_signature) for step in Step
                },
            )


def _placed_events(voice_lines: tuple[TimedVoiceLine, ...]) -> Iterator[_PlacedEvent]:
    for line in voice_lines:
        for voice in line.measures:
            for timed_event in voice.events:
                yield _PlacedEvent(timed_event=timed_event, staff_number=voice.staff_number)


def _was_read_from_full_score(element: Note | Rest) -> bool:
    provenance = element.provenance
    was_read = provenance.origin is ProvenanceOrigin.READ
    return was_read and provenance.source_number == MAIN_SOURCE_NUMBER


def _has_tie(*, element: Note | Rest, tie_end_ids: frozenset[ElementId]) -> bool:
    starts_a_tie = isinstance(element, Note) and element.tied_to_next
    return starts_a_tie or element.element_id in tie_end_ids


def _ids_where_a_tie_ends(voice_lines: tuple[TimedVoiceLine, ...]) -> frozenset[ElementId]:
    """A tie ends on the note of the same height in the event that follows in its voice."""
    tie_end_ids: set[ElementId] = set()
    for line in voice_lines:
        for placed in _placed_events((line,)):
            tie_end_ids.update(_ids_tied_from(line=line, timed_event=placed.timed_event))
    return frozenset(tie_end_ids)


def _ids_tied_from(*, line: TimedVoiceLine, timed_event: TimedEvent) -> Iterator[ElementId]:
    next_event = line.next_event_after(timed_event)
    if next_event is None:
        return
    tied_heights = {
        (note.pitch.step, note.pitch.octave)
        for note in notes_and_rests_of_event(timed_event.event)
        if isinstance(note, Note) and note.tied_to_next
    }
    for note in notes_and_rests_of_event(next_event.event):
        if isinstance(note, Note) and (note.pitch.step, note.pitch.octave) in tied_heights:
            yield note.element_id

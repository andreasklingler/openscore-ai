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
from app.domain.score.basics.signatures import KeySignature, TimeSignature
from app.domain.score.instruments.staff_position import alteration_in_key
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.directions import DirectionPlace, Dynamic
from app.domain.score.marks.lyrics import (
    FIRST_VERSE_NUMBER,
    further_syllables,
    written_syllable,
)
from app.domain.score.marks.repeats import RepeatMarks
from app.domain.score.marks.spanners import Spanner
from app.domain.score.model.events import (
    Chord,
    Event,
    Note,
    Rest,
    articulations_of_event,
    notes_and_rests_of_event,
    reading_of,
)
from app.domain.score.model.score import Part, Score
from app.domain.score.views.direction_places import dynamic_at, words_at
from app.domain.score.views.effective_signatures import EffectiveSignatures, effective_signatures
from app.domain.score.views.playback_order import repeat_marks_of_parts
from app.domain.score.views.tie_chains import tie_links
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
        next_element_ids: The notes or rest that directly follow in its voice: where a tie
            from it can lead. Empty at the end of the voice.
        syllable: The syllable of the first verse with its hyphens; empty if none.
        further_syllables: The verses from the second to the note's last one.
        dynamic: The dynamic at its time and staff.
        words: The tempo or other words there.
        repeat_marks: The repeat signs and ending of its bar, in any part.
        time_signature: The time signature in force in its bar.
        key_signature: The key in force in its bar, as its part writes it.
        spanners: The slurs and hairpins that start at it or its chord.
        articulations: The marks on it, of its whole chord; of a rest, at most a fermata.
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
    next_element_ids: tuple[ElementId, ...]
    syllable: str
    further_syllables: tuple[str, ...]
    dynamic: Dynamic | None
    words: str
    repeat_marks: RepeatMarks
    time_signature: TimeSignature | None
    key_signature: KeySignature | None
    spanners: tuple[Spanner, ...]
    articulations: tuple[Articulation, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _PlacedEvent:
    """An event and the staff it is written on."""

    timed_event: TimedEvent
    staff_number: int
    next_element_ids: tuple[ElementId, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _PartContext:
    """What the places of one part's notes are worked out from."""

    part: Part
    bar_repeats: tuple[RepeatMarks, ...]
    tie_end_ids: frozenset[ElementId]
    signatures: tuple[EffectiveSignatures, ...]


def places_of_notes(score: Score) -> Iterator[NotePlace]:
    """A note or rest has a place only if it was read from the full score."""
    bar_repeats = repeat_marks_of_parts(score.parts)
    for part in score.parts:
        yield from _places_in_part(part=part, bar_repeats=bar_repeats)


def _places_in_part(*, part: Part, bar_repeats: tuple[RepeatMarks, ...]) -> Iterator[NotePlace]:
    voice_lines = timed_events(part)
    context = _PartContext(
        part=part,
        bar_repeats=bar_repeats,
        tie_end_ids=_ids_where_a_tie_ends(voice_lines),
        signatures=effective_signatures(part),
    )
    for placed in _placed_events(voice_lines):
        elements = notes_and_rests_of_event(placed.timed_event.event)
        for element in filter(_was_read_from_full_score, elements):
            yield _place_of(element=element, placed=placed, context=context)


def _place_of(*, element: Note | Rest, placed: _PlacedEvent, context: _PartContext) -> NotePlace:
    position = placed.timed_event.position
    measure = context.part.measures[position.measure_index]
    key_signature = context.signatures[position.measure_index].key_signature
    is_tie_end = element.element_id in context.tie_end_ids
    lyrics = element.lyrics if isinstance(element, Note) else ()
    direction_place = DirectionPlace(offset=position.offset, staff_number=placed.staff_number)
    return NotePlace(
        element_id=element.element_id,
        page_number=element.provenance.page_number,
        bar_box=measure.provenance.bounding_box,
        note_box=element.provenance.bounding_box,
        reading=reading_of(element),
        staff_bar_id=f"{measure.element_id}-s{placed.staff_number}",
        onset=position.offset,
        is_in_chord=isinstance(placed.timed_event.event, Chord),
        is_tied=is_tie_end or _starts_a_tie(element),
        is_tied_over_bar_line=is_tie_end and position.offset == 0,
        key_alterations={
            step: alteration_in_key(step=step, key_signature=key_signature) for step in Step
        },
        next_element_ids=placed.next_element_ids,
        syllable=written_syllable(lyrics=lyrics, verse_number=FIRST_VERSE_NUMBER),
        further_syllables=further_syllables(lyrics),
        articulations=articulations_of_event(placed.timed_event.event),
        dynamic=dynamic_at(measure=measure, place=direction_place),
        words=words_at(measure=measure, place=direction_place),
        repeat_marks=context.bar_repeats[position.measure_index],
        time_signature=context.signatures[position.measure_index].time_signature,
        key_signature=context.signatures[position.measure_index].key_signature,
        spanners=_spanners_from(event=placed.timed_event.event, part=context.part),
    )


def _spanners_from(*, event: Event, part: Part) -> tuple[Spanner, ...]:
    ids = {element.element_id for element in notes_and_rests_of_event(event)}
    return tuple(spanner for spanner in part.spanners if spanner.start_element_id in ids)


def _placed_events(voice_lines: tuple[TimedVoiceLine, ...]) -> Iterator[_PlacedEvent]:
    for line in voice_lines:
        yield from _placed_events_of_line(line)


def _placed_events_of_line(line: TimedVoiceLine) -> Iterator[_PlacedEvent]:
    for voice in line.measures:
        for timed_event in voice.events:
            yield _PlacedEvent(
                timed_event=timed_event,
                staff_number=voice.staff_number,
                next_element_ids=_ids_following(line=line, timed_event=timed_event),
            )


def _ids_following(*, line: TimedVoiceLine, timed_event: TimedEvent) -> tuple[ElementId, ...]:
    next_event = line.next_event_after(timed_event)
    if next_event is None:
        return ()
    return tuple(element.element_id for element in notes_and_rests_of_event(next_event.event))


def _was_read_from_full_score(element: Note | Rest) -> bool:
    provenance = element.provenance
    was_read = provenance.origin is ProvenanceOrigin.READ
    return was_read and provenance.source_number == MAIN_SOURCE_NUMBER


def _starts_a_tie(element: Note | Rest) -> bool:
    return isinstance(element, Note) and element.tied_to_next


def _ids_where_a_tie_ends(voice_lines: tuple[TimedVoiceLine, ...]) -> frozenset[ElementId]:
    return frozenset(link.to_id for link in tie_links(voice_lines))

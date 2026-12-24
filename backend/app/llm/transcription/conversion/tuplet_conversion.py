"""Put the tuplets the AI read on the durations of a voice's events. Pure, without I/O.

A tuplet that fits nowhere is dropped, like a misplaced mark.
"""

from collections.abc import Sequence
from dataclasses import replace
from typing import assert_never

from app.domain.score.basics.duration import (
    ALLOWED_TUPLET_NOTE_COUNTS,
    Duration,
    TupletRatio,
)
from app.domain.score.basics.provenance import (
    EventReading,
    NoteReading,
    Provenance,
    RestReading,
)
from app.domain.score.model.events import (
    Chord,
    Event,
    Note,
    Rest,
)
from app.llm.transcription.schemas.marked_output_schema import (
    TupletOutput,
)


def events_with_tuplets(
    *, events: tuple[Event, ...], tuplets: Sequence[TupletOutput]
) -> tuple[Event, ...]:
    """Give each event inside a tuplet its ratio; an event is in at most one tuplet."""
    tupleted = list(events)
    taken_indexes: set[int] = set()
    for tuplet in tuplets:
        indexes = range(tuplet.first_event_number - 1, tuplet.last_event_number)
        ratio = _ratio_of(tuplet)
        is_misplaced = not indexes or indexes.stop > len(events)
        if ratio is None or is_misplaced or not taken_indexes.isdisjoint(indexes):
            continue
        taken_indexes.update(indexes)
        for index in indexes:
            tupleted[index] = _event_in_tuplet(event=events[index], ratio=ratio)
    return tuple(tupleted)


def _ratio_of(tuplet: TupletOutput) -> TupletRatio | None:
    """The tuplet's ratio, or None for counts that no tuplet has."""
    counts = (tuplet.actual_notes, tuplet.normal_notes)
    if not all(count in ALLOWED_TUPLET_NOTE_COUNTS for count in counts):
        return None
    if tuplet.actual_notes == tuplet.normal_notes:
        return None
    return TupletRatio(actual_notes=tuplet.actual_notes, normal_notes=tuplet.normal_notes)


def _event_in_tuplet(*, event: Event, ratio: TupletRatio) -> Event:
    """The event with the ratio on its duration; a full-measure rest is in no tuplet."""
    match event:
        case Note():
            return _note_in_tuplet(note=event, ratio=ratio)
        case Rest():
            if event.is_full_measure:
                return event
            return replace(
                event,
                duration=_duration_in_tuplet(event.duration, ratio=ratio),
                provenance=_alternatives_in_tuplet(event.provenance, ratio=ratio),
            )
        case Chord():
            notes = tuple(_note_in_tuplet(note=note, ratio=ratio) for note in event.notes)
            return Chord(notes=notes)
        case _:
            assert_never(event)


def _note_in_tuplet(*, note: Note, ratio: TupletRatio) -> Note:
    return replace(
        note,
        duration=_duration_in_tuplet(note.duration, ratio=ratio),
        provenance=_alternatives_in_tuplet(note.provenance, ratio=ratio),
    )


def _alternatives_in_tuplet(provenance: Provenance, *, ratio: TupletRatio) -> Provenance:
    """Put the other readings in the tuplet too, so that accepting one keeps the note in it."""
    alternatives = tuple(
        replace(alternative, reading=_reading_in_tuplet(alternative.reading, ratio=ratio))
        for alternative in provenance.alternative_readings
    )
    return replace(provenance, alternative_readings=alternatives)


def _reading_in_tuplet(reading: EventReading, *, ratio: TupletRatio) -> EventReading:
    match reading:
        case NoteReading():
            return replace(reading, duration=_duration_in_tuplet(reading.duration, ratio=ratio))
        case RestReading():
            if reading.is_full_measure:
                return reading
            return replace(reading, duration=_duration_in_tuplet(reading.duration, ratio=ratio))
        case _:
            assert_never(reading)


def _duration_in_tuplet(duration: Duration, *, ratio: TupletRatio) -> Duration:
    return replace(duration, tuplet=ratio)

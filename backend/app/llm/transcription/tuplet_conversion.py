"""Put the tuplets the AI read on the durations of a voice's events. Pure, without I/O.

A tuplet that fits nowhere is dropped, like a misplaced mark.
"""

from collections.abc import Sequence
from dataclasses import replace
from typing import assert_never

from app.domain.score.duration import ALLOWED_TUPLET_NOTE_COUNTS, Duration, TupletRatio
from app.domain.score.events import Chord, Event, Note, Rest
from app.llm.transcription.marked_output_schema import TupletOutput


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
            return replace(event, duration=_duration_in_tuplet(event.duration, ratio=ratio))
        case Rest():
            if event.is_full_measure:
                return event
            return replace(event, duration=_duration_in_tuplet(event.duration, ratio=ratio))
        case Chord():
            notes = tuple(
                replace(note, duration=_duration_in_tuplet(note.duration, ratio=ratio))
                for note in event.notes
            )
            return Chord(notes=notes)
        case _:
            assert_never(event)


def _duration_in_tuplet(duration: Duration, *, ratio: TupletRatio) -> Duration:
    return replace(duration, tuplet=ratio)

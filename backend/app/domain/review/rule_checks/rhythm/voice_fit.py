"""What a voice adds up to in its measure, and why it does not fill it."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from typing import assert_never

from app.domain.score.basics.provenance import (
    EventReading,
    NoteReading,
    RestReading,
)
from app.domain.score.model.events import (
    Chord,
    Note,
    Rest,
)
from app.domain.score.views.timed_events import (
    TimedEvent,
)


class Mismatch(StrEnum):
    """Why a voice does not fill its measure."""

    EMPTY_VOICE = "empty_voice"
    FULL_MEASURE_REST_WITH_OTHERS = "full_measure_rest_with_others"
    WRONG_TOTAL_LENGTH = "wrong_total_length"


@dataclass(frozen=True, slots=True, kw_only=True)
class EventFit:
    """What an event, or a reading in its place, adds to the measure."""

    length: Fraction
    is_full_measure_rest: bool = False


def mismatch_of_event_fits(
    *, event_fits: Sequence[EventFit], measure_length: Fraction
) -> Mismatch | None:
    """Return why the events do not fill the measure, or `None` when they fill it exactly."""
    if len(event_fits) == 0:
        return Mismatch.EMPTY_VOICE
    has_full_measure_rest = any(event_fit.is_full_measure_rest for event_fit in event_fits)
    if has_full_measure_rest and len(event_fits) > 1:
        return Mismatch.FULL_MEASURE_REST_WITH_OTHERS
    if total_length(event_fits) != measure_length:
        return Mismatch.WRONG_TOTAL_LENGTH
    return None


def total_length(event_fits: Sequence[EventFit]) -> Fraction:
    """Add up the lengths of the events."""
    return sum((event_fit.length for event_fit in event_fits), start=Fraction(0))


def fit_of_timed_event(timed_event: TimedEvent) -> EventFit:
    """The timed length already counts a full-measure rest as the whole measure."""
    event = timed_event.event
    match event:
        case Note() | Chord():
            return EventFit(length=timed_event.length)
        case Rest():
            return EventFit(length=timed_event.length, is_full_measure_rest=event.is_full_measure)
        case _:
            assert_never(event)


def fit_of_reading(*, reading: EventReading, measure_length: Fraction) -> EventFit:
    """What the event would add to the measure if it were read this way."""
    match reading:
        case NoteReading():
            return EventFit(length=reading.duration.length())
        case RestReading():
            if reading.is_full_measure:
                return EventFit(length=measure_length, is_full_measure_rest=True)
            return EventFit(length=reading.duration.length())
        case _:
            assert_never(reading)

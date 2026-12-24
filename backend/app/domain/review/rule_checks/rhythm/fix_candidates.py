"""What every way to fix a voice's length is built from: the voice, a candidate and its content."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import assert_never

from app.domain.review.model.edits import RemoveTie
from app.domain.review.model.issues import SuggestedFix
from app.domain.review.rule_checks.basics.descriptions import describe_reading
from app.domain.review.rule_checks.rhythm.voice_fit import (
    EventFit,
    fit_of_timed_event,
    mismatch_of_event_fits,
)
from app.domain.score.basics.duration import Duration
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.provenance import EventReading, NoteReading, RestReading
from app.domain.score.model.events import Note, Rest, notes_and_rests_of_event, notes_of_event
from app.domain.score.views.timed_events import TimedEvent


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceToFix:
    """A voice that does not fill its measure.

    Attributes:
        measure_id: The measure.
        voice_number: The voice line.
        events: The voice's notes, rests and chords in time order.
        measure_length: The length the time signature in force asks for.
        reference_rhythms: The event lengths of the voices of the same measure, in any part,
            that do fill it.
    """

    measure_id: ElementId
    voice_number: int
    events: tuple[TimedEvent, ...]
    measure_length: Fraction
    reference_rhythms: frozenset[tuple[Fraction, ...]]


type VoiceContent = tuple[EventReading, ...]
"""What one event holds: one reading per note of a chord, else one."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Candidate:
    """A fix with what it is ranked by."""

    fix: SuggestedFix
    resulting_events: tuple[VoiceContent, ...]
    """What the voice holds after the fix: fixes with equal results are one choice."""
    resulting_lengths: tuple[Fraction, ...]
    changed_position: int | None = None
    """The one event the fix changes or removes, counted from 1."""
    is_alternative_reading: bool = False
    changed_confidence: float
    change_size: Fraction

    def rank(
        self, reference_rhythms: frozenset[tuple[Fraction, ...]]
    ) -> tuple[bool, bool, float, Fraction]:
        """Lower ranks come first."""
        follows_another_voice = self.resulting_lengths in reference_rhythms
        return (
            not follows_another_voice,
            not self.is_alternative_reading,
            self.changed_confidence,
            self.change_size,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadingAt:
    """Another reading for one element of the voice."""

    event_position: int
    element: Note | Rest
    reading: EventReading


def current_content(voice: VoiceToFix) -> list[VoiceContent]:
    """Return what the voice's events hold now, one reading per note or rest."""
    return [_content_of(timed_event) for timed_event in voice.events]


def content_with_last_tie_removed(contents: Sequence[VoiceContent]) -> list[VoiceContent]:
    """The contents after `ties_to_remove_at_end` has been applied to them."""
    if len(contents) == 0:
        return []
    untied_readings = tuple(
        replace(reading, tied_to_next=False) if isinstance(reading, NoteReading) else reading
        for reading in contents[-1]
    )
    return [*contents[:-1], untied_readings]


def _content_of(timed_event: TimedEvent) -> VoiceContent:
    return tuple(reading_of(element) for element in notes_and_rests_of_event(timed_event.event))


def reading_of(element: Note | Rest) -> EventReading:
    """Return what a note or rest says, without where it was read."""
    match element:
        case Note():
            return NoteReading(
                pitch=element.pitch,
                duration=element.duration,
                tied_to_next=element.tied_to_next,
            )
        case Rest():
            return RestReading(duration=element.duration, is_full_measure=element.is_full_measure)
        case _:
            assert_never(element)


def current_fits(voice: VoiceToFix) -> list[EventFit]:
    """Return how each event of the voice fits its measure now."""
    return [fit_of_timed_event(timed_event) for timed_event in voice.events]


def fills_measure(*, fits: Sequence[EventFit], voice: VoiceToFix) -> bool:
    """Whether events with these fits fill the voice's measure exactly."""
    mismatch = mismatch_of_event_fits(event_fits=fits, measure_length=voice.measure_length)
    return mismatch is None


def lengths_of_fits(fits: Sequence[EventFit]) -> tuple[Fraction, ...]:
    """Return the length of each event, in order."""
    return tuple(fit.length for fit in fits)


def with_duration(*, element: Note | Rest, duration: Duration) -> EventReading | None:
    """The element as read, with another duration.

    `None` for a full-measure rest, and for a change to a note or rest in a tuplet: the offered
    durations are plain ones, so they would take it out of its tuplet.
    """
    if element.duration.tuplet is not None and duration != element.duration:
        return None
    match element:
        case Note():
            return NoteReading(
                pitch=element.pitch, duration=duration, tied_to_next=element.tied_to_next
            )
        case Rest():
            if element.is_full_measure:
                return None
            return RestReading(duration=duration)
        case _:
            assert_never(element)


def describe_element(element: Note | Rest) -> str:
    """Name a note or rest in words for a fix description."""
    reading = with_duration(element=element, duration=element.duration)
    if reading is None:
        return "full-measure rest"
    return describe_reading(reading)


def with_article(words: str) -> str:
    """Put `a` or `an` in front of the words."""
    article = "an" if words.startswith("eighth") else "a"
    return f"{article} {words}"


def ties_to_remove_at_end(events: Sequence[TimedEvent]) -> tuple[RemoveTie, ...]:
    """A tie on the last of these events would lead into whatever now follows it, so it goes."""
    if len(events) == 0:
        return ()
    return tuple(
        RemoveTie(element_id=note.element_id)
        for note in notes_of_event(events[-1].event)
        if note.tied_to_next
    )

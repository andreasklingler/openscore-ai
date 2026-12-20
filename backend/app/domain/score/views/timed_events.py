"""Every event of a part placed in time, grouped by voice line.

Durations are exact fractions, so events in different parts at the same moment get equal
positions. Rule checks and later views (vertical slices for harmony) read time from here.
"""

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from typing import assert_never

from app.domain.score.events import Event, Note, Rest
from app.domain.score.measure import Voice
from app.domain.score.score import Part
from app.domain.score.signatures import TimeSignature
from app.domain.score.views.effective_signatures import EffectiveSignatures, effective_signatures
from app.domain.score.views.score_position import MEASURE_START, ScorePosition


@dataclass(frozen=True, slots=True, kw_only=True)
class TimedEvent:
    """An event with its place and length in time.

    Attributes:
        event: The note or rest itself.
        position: Where the event starts.
        length: How long the event sounds, as a fraction of a whole note. A full-measure rest
            lasts the measure's length; with no time signature in force it falls back to its
            written length.
        staff_number: The staff of the voice the event is written in.
    """

    event: Event
    position: ScorePosition
    length: Fraction
    staff_number: int


@dataclass(frozen=True, slots=True, kw_only=True)
class TimedVoiceLine:
    """All events of one voice line of a part, across all measures, in time order.

    The event after `events[i]` in the line is `events[i + 1]`, also across bar lines and page
    breaks, which is where a tie leads.

    Attributes:
        voice_number: The voice number shared by the voices that make up the line.
        events: The events, ordered by position.
    """

    voice_number: int
    events: tuple[TimedEvent, ...]


def measure_length(time_signature: TimeSignature) -> Fraction:
    """Return the length of a full measure as a fraction of a whole note, e.g. 3/4 for 3/4.

    Args:
        time_signature: The time signature in force.

    Returns:
        The number of beats times the length of one beat unit.
    """
    beat_length = Fraction(numerator=1, denominator=time_signature.beat_unit)
    return time_signature.beats * beat_length


def timed_events(part: Part) -> tuple[TimedVoiceLine, ...]:
    """Place every event of every voice line of a part in time.

    Args:
        part: The part to read.

    Returns:
        One voice line per voice number, ordered by voice number. A measure without a voice of
        that number adds no events to the line.
    """
    signatures_per_measure = effective_signatures(part)
    timed_events_by_voice_number: defaultdict[int, list[TimedEvent]] = defaultdict(list)
    for measure, signatures in zip(part.measures, signatures_per_measure, strict=True):
        for voice in measure.voices:
            timed_voice = _timed_events_of_voice(voice=voice, signatures=signatures)
            timed_events_by_voice_number[voice.voice_number].extend(timed_voice)
    voice_numbers_in_order = sorted(timed_events_by_voice_number)
    return tuple(
        TimedVoiceLine(
            voice_number=voice_number,
            events=tuple(timed_events_by_voice_number[voice_number]),
        )
        for voice_number in voice_numbers_in_order
    )


def _timed_events_of_voice(*, voice: Voice, signatures: EffectiveSignatures) -> list[TimedEvent]:
    """Place the events of one voice in one measure one after the other, from the start."""
    timed_voice: list[TimedEvent] = []
    offset = MEASURE_START
    for event in voice.events:
        position = ScorePosition(measure_index=signatures.measure_index, offset=offset)
        length = _sounding_length(event=event, time_signature=signatures.time_signature)
        timed_event = TimedEvent(
            event=event, position=position, length=length, staff_number=voice.staff_number
        )
        timed_voice.append(timed_event)
        offset += length
    return timed_voice


def _sounding_length(*, event: Event, time_signature: TimeSignature | None) -> Fraction:
    match event:
        case Note():
            return event.duration.length()
        case Rest():
            return _rest_length(rest=event, time_signature=time_signature)
        case _:
            assert_never(event)


def _rest_length(*, rest: Rest, time_signature: TimeSignature | None) -> Fraction:
    """A full-measure rest fills the measure; without a time signature, use its written length."""
    if rest.is_full_measure and time_signature is not None:
        return measure_length(time_signature)
    return rest.duration.length()

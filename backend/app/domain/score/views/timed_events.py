"""Every event of a part placed in time, grouped by voice line and measure.

Durations are exact fractions, so events in different parts at the same moment get equal
positions. Rule checks and later views (vertical slices for harmony) read time from here.
"""

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from typing import assert_never

from app.domain.score.basics.score_position import (
    MEASURE_START,
    ScorePosition,
)
from app.domain.score.basics.signatures import (
    TimeSignature,
)
from app.domain.score.model.events import (
    Chord,
    Event,
    Note,
    Rest,
    notes_and_rests_of_event,
)
from app.domain.score.model.measure import (
    Voice,
)
from app.domain.score.model.score import (
    Part,
)
from app.domain.score.views.effective_signatures import (
    EffectiveSignatures,
    effective_signatures,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class TimedEvent:
    """An event with its place and length in time.

    Attributes:
        event: The note, rest or chord itself.
        position: Where the event starts.
        length: How long the event lasts, as a fraction of a whole note. A full-measure rest
            lasts the measure's length; with no time signature in force it falls back to its
            written length.
    """

    event: Event
    position: ScorePosition
    length: Fraction


@dataclass(frozen=True, slots=True, kw_only=True)
class TimedVoiceInMeasure:
    """The timed events of one voice in one measure.

    Attributes:
        measure_index: The measure the voice belongs to.
        staff_number: The staff the voice is written on.
        events: The events in time order. Empty if the voice exists but nothing was read.
    """

    measure_index: int
    staff_number: int
    events: tuple[TimedEvent, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class TimedVoiceLine:
    """One voice line of a part: its voice in each measure that has one, in measure order.

    A measure without a voice of this number has no entry, so a gap in the line stays visible.

    Attributes:
        voice_number: The voice number shared by the voices that make up the line.
        measures: One entry per measure that has this voice, ordered by measure index.
    """

    voice_number: int
    measures: tuple[TimedVoiceInMeasure, ...]

    def next_event_after(self, timed_event: TimedEvent) -> TimedEvent | None:
        """Return the event that directly follows `timed_event` in this line: where a tie leads.

        Finding the event scans the line, which is fine at the size of a sheet.

        Args:
            timed_event: An event of this line.

        Returns:
            The next event in the same measure, else the first event of this voice in the next
            measure. `None` at the end of the line, and where the next measure has no voice of
            this number or an empty one.

        Raises:
            ValueError: If `timed_event` is not part of this line. This is a caller's mistake,
                not a broken domain invariant, so it is not an `InvalidDomainValueError`.
        """
        position_in_line = self._position_of_measure_holding(timed_event)
        voice_in_measure = self.measures[position_in_line]
        position_in_measure = voice_in_measure.events.index(timed_event)
        is_last_in_measure = position_in_measure == len(voice_in_measure.events) - 1
        if not is_last_in_measure:
            return voice_in_measure.events[position_in_measure + 1]
        return self._first_event_of_next_measure(position_in_line)

    def _position_of_measure_holding(self, timed_event: TimedEvent) -> int:
        """The position in `measures` of the entry that holds `timed_event`."""
        for position_in_line, voice_in_measure in enumerate(self.measures):
            if timed_event in voice_in_measure.events:
                return position_in_line
        first_element = notes_and_rests_of_event(timed_event.event)[0]
        message = f"event {first_element.element_id} is not in voice line {self.voice_number}"
        raise ValueError(message)

    def _first_event_of_next_measure(self, position_in_line: int) -> TimedEvent | None:
        """The first event of the entry after `position_in_line`, if it is the very next measure."""
        next_position_in_line = position_in_line + 1
        if next_position_in_line == len(self.measures):
            return None
        current_measure_index = self.measures[position_in_line].measure_index
        next_voice_in_measure = self.measures[next_position_in_line]
        is_next_measure = next_voice_in_measure.measure_index == current_measure_index + 1
        if not is_next_measure or len(next_voice_in_measure.events) == 0:
            return None
        return next_voice_in_measure.events[0]


def timed_events(part: Part) -> tuple[TimedVoiceLine, ...]:
    """Place every event of every voice line of a part in time.

    Args:
        part: The part to read.

    Returns:
        One voice line per voice number, ordered by voice number.
    """
    signatures_per_measure = effective_signatures(part)
    voices_by_voice_number: defaultdict[int, list[TimedVoiceInMeasure]] = defaultdict(list)
    for measure, signatures in zip(part.measures, signatures_per_measure, strict=True):
        for voice in measure.voices:
            timed_voice = _timed_voice_in_measure(voice=voice, signatures=signatures)
            voices_by_voice_number[voice.voice_number].append(timed_voice)
    voice_lines: list[TimedVoiceLine] = []
    for voice_number in sorted(voices_by_voice_number):
        voices_of_line = tuple(voices_by_voice_number[voice_number])
        voice_lines.append(TimedVoiceLine(voice_number=voice_number, measures=voices_of_line))
    return tuple(voice_lines)


def _timed_voice_in_measure(
    *, voice: Voice, signatures: EffectiveSignatures
) -> TimedVoiceInMeasure:
    events = timed_voice_events(
        voice=voice,
        measure_index=signatures.measure_index,
        time_signature=signatures.time_signature,
    )
    return TimedVoiceInMeasure(
        measure_index=signatures.measure_index, staff_number=voice.staff_number, events=events
    )


def timed_voice_events(
    *, voice: Voice, measure_index: int, time_signature: TimeSignature | None
) -> tuple[TimedEvent, ...]:
    """Place the events of one voice in one measure one after the other, from the start."""
    events_in_time: list[TimedEvent] = []
    offset = MEASURE_START
    for event in voice.events:
        position = ScorePosition(measure_index=measure_index, offset=offset)
        length = _event_length(event=event, time_signature=time_signature)
        events_in_time.append(TimedEvent(event=event, position=position, length=length))
        offset += length
    return tuple(events_in_time)


def _event_length(*, event: Event, time_signature: TimeSignature | None) -> Fraction:
    match event:
        case Note() | Chord():
            return event.duration.length()
        case Rest():
            return _rest_length(rest=event, time_signature=time_signature)
        case _:
            assert_never(event)


def _rest_length(*, rest: Rest, time_signature: TimeSignature | None) -> Fraction:
    """A full-measure rest fills the measure; without a time signature, use its written length."""
    if rest.is_full_measure and time_signature is not None:
        return time_signature.measure_length()
    return rest.duration.length()

"""The notes of a part as they sound: pitch, start and length in time, ties joined.

MIDI has no measures and no ties, only notes that start and stop. Measures start where the
earlier measures end by their time signature (4/4 where none is printed), so parts with the same
time signatures line up by measure index even where a measure was read with too few notes.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from fractions import Fraction

from app.domain.score.element_id import ElementId
from app.domain.score.events import notes_and_rests_of_event, notes_of_event
from app.domain.score.pitch import Pitch
from app.domain.score.score import Part
from app.domain.score.views.effective_signatures import effective_signatures
from app.domain.score.views.timed_events import TimedEvent, TimedVoiceLine, timed_events
from app.exporters.loudness import (
    UNMARKED_VELOCITY,
    Loudness,
    PartTimes,
    TimeSpan,
    loudness_of_part,
)
from app.exporters.signatures_for_export import signatures_for_export
from app.exporters.tie_marks import TieMark, tie_marks_of_part

SCORE_START = Fraction(0)

_MARKS_OF_TIED_INTO_NOTES = frozenset({TieMark.STOP, TieMark.CONTINUE})
"""Marks of notes that a tie leads into: they lengthen the note before instead of sounding anew."""

_MARKS_OF_TIED_FROM_NOTES = frozenset({TieMark.START, TieMark.CONTINUE})
"""Marks of notes with a tie to the next event."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SoundingNote:
    """One note as it sounds.

    Attributes:
        pitch: The sounding pitch. For tied notes, the pitch of the first note of the tie.
        start: When the note starts, in whole notes from the start of the score.
        length: How long it sounds, in whole notes. Tied notes add up.
        velocity: How loud it starts, as a MIDI velocity.
    """

    pitch: Pitch
    start: Fraction
    length: Fraction
    velocity: int = UNMARKED_VELOCITY


@dataclass(frozen=True, slots=True, kw_only=True)
class SoundingVoiceLine:
    """The sounding notes of one voice line.

    Attributes:
        voice_number: The voice number of the line.
        notes: The notes in time order.
    """

    voice_number: int
    notes: tuple[SoundingNote, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _PartTiming:
    """What placing one part's notes in time needs to know about the whole part."""

    measure_start_times: tuple[Fraction, ...]
    tie_marks: Mapping[ElementId, TieMark]
    loudness: Loudness


def sounding_voice_lines(part: Part) -> tuple[SoundingVoiceLine, ...]:
    """Return the sounding notes of every voice line of a part.

    Args:
        part: The part to read.

    Returns:
        One entry per voice line, ordered by voice number. Rests leave gaps between notes.
    """
    voice_lines = timed_events(part)
    start_times = measure_start_times(part)
    part_times = PartTimes(
        measure_start_times=start_times,
        element_spans=_element_spans(voice_lines=voice_lines, measure_start_times=start_times),
    )
    part_timing = _PartTiming(
        measure_start_times=start_times,
        tie_marks=tie_marks_of_part(part),
        loudness=loudness_of_part(part=part, part_times=part_times),
    )
    return tuple(
        _sounding_voice_line(voice_line=voice_line, part_timing=part_timing)
        for voice_line in voice_lines
    )


def _element_spans(
    *, voice_lines: tuple[TimedVoiceLine, ...], measure_start_times: tuple[Fraction, ...]
) -> Mapping[ElementId, TimeSpan]:
    """When every note and rest starts and ends, for the hairpins that name them."""
    element_spans: dict[ElementId, TimeSpan] = {}
    timed_events_of_part = (
        timed_event
        for voice_line in voice_lines
        for voice_in_measure in voice_line.measures
        for timed_event in voice_in_measure.events
    )
    for timed_event in timed_events_of_part:
        position = timed_event.position
        start = measure_start_times[position.measure_index] + position.offset
        span = TimeSpan(start=start, end=start + timed_event.length)
        for element in notes_and_rests_of_event(timed_event.event):
            element_spans[element.element_id] = span
    return element_spans


def measure_start_times(part: Part) -> tuple[Fraction, ...]:
    """Return when each measure starts, in whole notes from the start of the score.

    Args:
        part: The part to read.

    Returns:
        One start time per measure, in measure order. Each measure lasts as long as its time
        signature in force says, 4/4 where none has been printed.
    """
    start_times: list[Fraction] = []
    next_measure_start = SCORE_START
    for signatures in effective_signatures(part):
        start_times.append(next_measure_start)
        time_signature = signatures_for_export(signatures).time_signature
        next_measure_start += time_signature.measure_length()
    return tuple(start_times)


def _sounding_voice_line(
    *, voice_line: TimedVoiceLine, part_timing: _PartTiming
) -> SoundingVoiceLine:
    notes: list[SoundingNote] = []
    # Where in `notes` the notes are that the event before ties into the current one. Tracked
    # here, not read off the times: after an overfull measure a note ends too late.
    open_ties: list[int] = []
    for voice_in_measure in voice_line.measures:
        for timed_event in voice_in_measure.events:
            start = _start_time(timed_event=timed_event, part_timing=part_timing)
            ties_into_event, open_ties = open_ties, []
            for note in notes_of_event(timed_event.event):
                tie_mark = part_timing.tie_marks.get(note.element_id)
                if tie_mark in _MARKS_OF_TIED_INTO_NOTES:
                    index = _take_tie_source(
                        notes=notes, ties_into_event=ties_into_event, pitch=note.pitch
                    )
                    _extend_note(notes=notes, index=index, end=start + timed_event.length)
                else:
                    index = len(notes)
                    sounding_note = SoundingNote(
                        pitch=note.pitch,
                        start=start,
                        length=timed_event.length,
                        velocity=part_timing.loudness.velocity_at(start),
                    )
                    notes.append(sounding_note)
                if tie_mark in _MARKS_OF_TIED_FROM_NOTES:
                    open_ties.append(index)
    return SoundingVoiceLine(voice_number=voice_line.voice_number, notes=tuple(notes))


def _start_time(*, timed_event: TimedEvent, part_timing: _PartTiming) -> Fraction:
    position = timed_event.position
    return part_timing.measure_start_times[position.measure_index] + position.offset


def _take_tie_source(*, notes: list[SoundingNote], ties_into_event: list[int], pitch: Pitch) -> int:
    """Remove and return the index of an open tie of this pitch.

    `tie_marks_of_part` marks a note as tied into only if the event right before it in the same
    voice line has its own note of the same pitch with a tie, so there is one.
    """
    index = next(index for index in ties_into_event if notes[index].pitch == pitch)
    ties_into_event.remove(index)
    return index


def _extend_note(*, notes: list[SoundingNote], index: int, end: Fraction) -> None:
    """Let a note sound until `end`, because a tie leads from it into the current note."""
    tied_note = notes[index]
    notes[index] = replace(tied_note, length=end - tied_note.start)

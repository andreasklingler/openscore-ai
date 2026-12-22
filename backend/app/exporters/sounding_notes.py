"""The notes of a part as they sound: pitch, start and length in time, ties joined.

MIDI has no measures and no ties, only notes that start and stop. Measures start where the
earlier measures end by their time signature (4/4 where none is printed), so parts with the same
time signatures line up by measure index even where a measure was read with too few notes.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction

from app.domain.score.element_id import ElementId
from app.domain.score.events import notes_of_event
from app.domain.score.pitch import Pitch
from app.domain.score.score import Part
from app.domain.score.views.effective_signatures import effective_signatures
from app.domain.score.views.timed_events import TimedEvent, TimedVoiceLine, timed_events
from app.exporters.signatures_for_export import signatures_for_export
from app.exporters.tie_marks import TieMark, tie_marks_of_part

SCORE_START = Fraction(0)

_MARKS_OF_TIED_INTO_NOTES = frozenset({TieMark.STOP, TieMark.CONTINUE})
"""Marks of notes that a tie leads into: they lengthen the note before instead of sounding anew."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SoundingNote:
    """One note as it sounds.

    Attributes:
        pitch: The sounding pitch. For tied notes, the pitch of the first note of the tie.
        start: When the note starts, in whole notes from the start of the score.
        length: How long it sounds, in whole notes. Tied notes add up.
    """

    pitch: Pitch
    start: Fraction
    length: Fraction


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


def sounding_voice_lines(part: Part) -> tuple[SoundingVoiceLine, ...]:
    """Return the sounding notes of every voice line of a part.

    Args:
        part: The part to read.

    Returns:
        One entry per voice line, ordered by voice number. Rests leave gaps between notes.
    """
    part_timing = _PartTiming(
        measure_start_times=measure_start_times(part), tie_marks=tie_marks_of_part(part)
    )
    return tuple(
        _sounding_voice_line(voice_line=voice_line, part_timing=part_timing)
        for voice_line in timed_events(part)
    )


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
    for voice_in_measure in voice_line.measures:
        for timed_event in voice_in_measure.events:
            start = _start_time(timed_event=timed_event, part_timing=part_timing)
            for note in notes_of_event(timed_event.event):
                tie_mark = part_timing.tie_marks.get(note.element_id)
                if tie_mark in _MARKS_OF_TIED_INTO_NOTES:
                    _extend_tied_note(notes=notes, pitch=note.pitch, end=start + timed_event.length)
                else:
                    sounding_note = SoundingNote(
                        pitch=note.pitch, start=start, length=timed_event.length
                    )
                    notes.append(sounding_note)
    return SoundingVoiceLine(voice_number=voice_line.voice_number, notes=tuple(notes))


def _start_time(*, timed_event: TimedEvent, part_timing: _PartTiming) -> Fraction:
    position = timed_event.position
    return part_timing.measure_start_times[position.measure_index] + position.offset


def _extend_tied_note(*, notes: list[SoundingNote], pitch: Pitch, end: Fraction) -> None:
    """Let the note a tie comes from sound until `end`.

    `tie_marks_of_part` marks a note as tied into only if the event right before it in the same
    voice line has its own note of the same pitch with a tie.
    """
    index = _index_of_tie_source(notes=notes, pitch=pitch, end=end)
    tie_source = notes[index]
    notes[index] = SoundingNote(
        pitch=tie_source.pitch, start=tie_source.start, length=end - tie_source.start
    )


def _index_of_tie_source(*, notes: list[SoundingNote], pitch: Pitch, end: Fraction) -> int:
    """The last note of this pitch that does not sound until `end` yet.

    Notes that do are of the current event, or a chord's other tie of this pitch extended them.
    """
    return next(
        index
        for index in reversed(range(len(notes)))
        if notes[index].pitch == pitch and notes[index].start + notes[index].length < end
    )

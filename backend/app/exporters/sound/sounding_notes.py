"""The notes of a part as they sound: concert pitch, start and length in time, ties joined.

MIDI has no measures and no ties, only notes that start and stop. Measures start where the
earlier measures end by their time signature (4/4 where none is printed), so parts with the same
time signatures line up by measure index even where a measure was read with too few notes.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from fractions import Fraction

from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch
from app.domain.score.instruments.transposition import Transposition, concert_pitch
from app.domain.score.model.events import Note, notes_and_rests_of_event, notes_of_event
from app.domain.score.model.score import Part
from app.domain.score.views.effective_signatures import effective_signatures
from app.domain.score.views.timed_events import TimedVoiceLine, timed_events
from app.exporters.sound.loudness import (
    UNMARKED_VELOCITY,
    Loudness,
    PartTimes,
    TimeSpan,
    loudness_of_part,
)
from app.exporters.sound.signatures_for_export import signatures_for_export
from app.exporters.sound.tie_marks import TieMark, tie_marks_of_part

SCORE_START = Fraction(0)

_MARKS_OF_TIED_INTO_NOTES = frozenset({TieMark.STOP, TieMark.CONTINUE})
"""Marks of notes that a tie leads into: they lengthen the note before instead of sounding anew."""

_MARKS_OF_TIED_FROM_NOTES = frozenset({TieMark.START, TieMark.CONTINUE})
"""Marks of notes with a tie to the next event."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SoundingNote:
    """One note as it sounds.

    Attributes:
        pitch: The concert pitch, after the part's transposition. For tied notes, the pitch of
            the first note of the tie.
        start: When the note starts, in whole notes from the start of the score.
        length: How long it sounds, in whole notes. Tied notes add up.
        velocity: How loud it starts, as a MIDI velocity.
        element_ids: The written notes that sound as this one, in playing order.
    """

    pitch: Pitch
    start: Fraction
    length: Fraction
    velocity: int = UNMARKED_VELOCITY
    # Not compared: two notes that sound the same are equal, whichever notes they are written as.
    element_ids: tuple[ElementId, ...] = field(default=(), compare=False)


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
class PlayedMeasure:
    """One playing of a measure.

    Attributes:
        measure_index: The written measure.
        start: When this playing starts, in whole notes from the start.
        length: How long it lasts, in whole notes.
        is_jumped_to: Whether the measure before in playing is not the measure written before.
    """

    measure_index: int
    start: Fraction
    length: Fraction
    is_jumped_to: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class _PartTiming:
    """What placing one part's notes in time needs to know about the whole part."""

    measure_start_times: tuple[Fraction, ...]
    tie_marks: Mapping[ElementId, TieMark]
    loudness: Loudness


def sounding_voice_lines(
    part: Part, *, measure_order: tuple[int, ...] = ()
) -> tuple[SoundingVoiceLine, ...]:
    """Return the sounding notes of every voice line of a part.

    Args:
        part: The part to read.
        measure_order: The measure indexes in the order they are played, empty for the
            written order.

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
    played_measures = played_measures_of(part=part, measure_order=measure_order)
    written_voice_lines = (
        _sounding_voice_line(
            voice_line=voice_line, part_timing=part_timing, played_measures=played_measures
        )
        for voice_line in voice_lines
    )
    return tuple(
        _at_concert_pitch(voice_line=voice_line, transposition=part.transposition)
        for voice_line in written_voice_lines
    )


def _at_concert_pitch(
    *, voice_line: SoundingVoiceLine, transposition: Transposition | None
) -> SoundingVoiceLine:
    """Move written pitches to concert pitch; done last, so ties are matched as written."""
    notes = tuple(
        replace(note, pitch=concert_pitch(note.pitch, transposition=transposition))
        for note in voice_line.notes
    )
    return replace(voice_line, notes=notes)


def played_measures_of(*, part: Part, measure_order: tuple[int, ...]) -> tuple[PlayedMeasure, ...]:
    """Place the measures one after the other in the order they are played."""
    order = measure_order or tuple(range(len(part.measures)))
    measure_lengths = _measure_lengths(part)
    played_measures: list[PlayedMeasure] = []
    played_start = SCORE_START
    previous_index: int | None = None
    for measure_index in order:
        is_jumped_to = previous_index is not None and measure_index != previous_index + 1
        played_measure = PlayedMeasure(
            measure_index=measure_index,
            start=played_start,
            length=measure_lengths[measure_index],
            is_jumped_to=is_jumped_to,
        )
        played_measures.append(played_measure)
        played_start += played_measure.length
        previous_index = measure_index
    return tuple(played_measures)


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
    for measure_length in _measure_lengths(part):
        start_times.append(next_measure_start)
        next_measure_start += measure_length
    return tuple(start_times)


def _measure_lengths(part: Part) -> tuple[Fraction, ...]:
    return tuple(
        signatures_for_export(signatures).time_signature.measure_length()
        for signatures in effective_signatures(part)
    )


def _sounding_voice_line(
    *,
    voice_line: TimedVoiceLine,
    part_timing: _PartTiming,
    played_measures: tuple[PlayedMeasure, ...],
) -> SoundingVoiceLine:
    voice_by_measure = {voice.measure_index: voice for voice in voice_line.measures}
    notes: list[SoundingNote] = []
    # Where in `notes` the notes are that the event before ties into the current one. Tracked
    # here, not read off the times: after an overfull measure a note ends too late.
    open_ties: list[int] = []
    for played_measure in played_measures:
        # A tie does not lead across a jump.
        if played_measure.is_jumped_to:
            open_ties = []
        voice_in_measure = voice_by_measure.get(played_measure.measure_index)
        if voice_in_measure is None:
            continue
        for timed_event in voice_in_measure.events:
            position = timed_event.position
            start = played_measure.start + position.offset
            written_start = (
                part_timing.measure_start_times[position.measure_index] + position.offset
            )
            ties_into_event, open_ties = open_ties, []
            for note in notes_of_event(timed_event.event):
                tie_mark = part_timing.tie_marks.get(note.element_id)
                index = None
                if tie_mark in _MARKS_OF_TIED_INTO_NOTES:
                    index = _take_tie_source(
                        notes=notes, ties_into_event=ties_into_event, pitch=note.pitch
                    )
                if index is None:
                    index = len(notes)
                    span = TimeSpan(start=start, end=start + timed_event.length)
                    velocity = part_timing.loudness.velocity_at(written_start)
                    notes.append(_struck_note(note=note, span=span, velocity=velocity))
                else:
                    tied_end = start + timed_event.length
                    notes[index] = _extended_note(
                        note=notes[index], end=tied_end, element_id=note.element_id
                    )
                if tie_mark in _MARKS_OF_TIED_FROM_NOTES:
                    open_ties.append(index)
    return SoundingVoiceLine(voice_number=voice_line.voice_number, notes=tuple(notes))


def _struck_note(*, note: Note, span: TimeSpan, velocity: int) -> SoundingNote:
    """A written note that sounds anew, not tied into by the note before."""
    return SoundingNote(
        pitch=note.pitch,
        start=span.start,
        length=span.end - span.start,
        velocity=velocity,
        element_ids=(note.element_id,),
    )


def _take_tie_source(
    *, notes: list[SoundingNote], ties_into_event: list[int], pitch: Pitch
) -> int | None:
    """Remove and return the index of an open tie of this pitch, or None if there is none.

    In written order there always is one (`tie_marks_of_part`). After a jump there may not be,
    and the note then sounds anew.
    """
    index = next((index for index in ties_into_event if notes[index].pitch == pitch), None)
    if index is not None:
        ties_into_event.remove(index)
    return index


def _extended_note(*, note: SoundingNote, end: Fraction, element_id: ElementId) -> SoundingNote:
    """The note sounding until `end`, because a tie leads from it into the note `element_id`."""
    element_ids = (*note.element_ids, element_id)
    return replace(note, length=end - note.start, element_ids=element_ids)

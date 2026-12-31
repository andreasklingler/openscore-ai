"""The piece as the app plays it, by the same rules as the MIDI export."""

from fractions import Fraction

from app.domain.jobs.playback import Playback, PlayedLine, PlayedNote
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch, semitones_above_c0
from app.domain.score.model.measure import Measure, notes_and_rests_of_measure
from app.domain.score.model.score import Part, Score
from app.domain.score.views.playback_order import (
    jump_marks_of_parts,
    playback_order,
    repeat_marks_of_parts,
)
from app.exporters.sound.sounding_notes import (
    SoundingNote,
    played_measures,
    shared_measure_lengths,
    sounding_voice_lines,
)

MIDI_NUMBER_OF_C0 = 12


def playback_of_score(score: Score, *, quarter_notes_per_minute: int) -> Playback:
    """Play the piece with its repeats, endings and jumps, every part in the same order.

    Args:
        score: The piece.
        quarter_notes_per_minute: The tempo of the whole piece.
    """
    measure_order = playback_order(
        repeat_marks_of_parts(score.parts), jump_marks=jump_marks_of_parts(score.parts)
    )
    measure_lengths = shared_measure_lengths(score.parts)
    lines: list[PlayedLine] = []
    for part in score.parts:
        part_lines = _played_lines_of(
            part=part, measure_order=measure_order, measure_lengths=measure_lengths
        )
        lines.extend(part_lines)
    measures = played_measures(measure_lengths=measure_lengths, measure_order=measure_order)
    return Playback(
        quarter_notes_per_minute=quarter_notes_per_minute,
        lines=tuple(lines),
        measures=measures,
        measure_element_ids=_measure_element_ids(score.parts),
    )


def _measure_element_ids(parts: tuple[Part, ...]) -> tuple[tuple[ElementId, ...], ...]:
    measures_side_by_side = zip(*(part.measures for part in parts), strict=True)
    return tuple(_element_ids_of(measures) for measures in measures_side_by_side)


def _element_ids_of(measures: tuple[Measure, ...]) -> tuple[ElementId, ...]:
    element_ids: list[ElementId] = []
    for measure in measures:
        element_ids.extend(element.element_id for element in notes_and_rests_of_measure(measure))
    return tuple(element_ids)


def _played_lines_of(
    *, part: Part, measure_order: tuple[int, ...], measure_lengths: tuple[Fraction, ...]
) -> tuple[PlayedLine, ...]:
    voice_lines = sounding_voice_lines(
        part, measure_order=measure_order, measure_lengths=measure_lengths
    )
    return tuple(
        PlayedLine(
            part_id=part.element_id,
            part_name=part.name,
            voice_number=voice_line.voice_number,
            notes=tuple(_played_note(note) for note in voice_line.notes),
        )
        for voice_line in voice_lines
    )


def _played_note(note: SoundingNote) -> PlayedNote:
    return PlayedNote(
        element_ids=note.element_ids,
        start=note.start,
        length=note.length,
        midi_pitch=_midi_number(note.pitch),
        velocity=note.velocity,
    )


def _midi_number(pitch: Pitch) -> int:
    return MIDI_NUMBER_OF_C0 + semitones_above_c0(pitch)

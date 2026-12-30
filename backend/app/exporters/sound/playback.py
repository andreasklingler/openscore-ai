"""The piece as the app plays it, by the same rules as the MIDI export."""

from app.domain.jobs.playback import Playback, PlayedBar, PlayedLine, PlayedNote
from app.domain.score.basics.pitch import Pitch, semitones_above_c0
from app.domain.score.model.score import Part, Score
from app.domain.score.views.playback_order import (
    jump_marks_of_parts,
    playback_order,
    repeat_marks_of_parts,
)
from app.exporters.sound.sounding_notes import (
    SoundingNote,
    played_measures_of,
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
    lines = tuple(
        line
        for part in score.parts
        for line in _played_lines_of(part=part, measure_order=measure_order)
    )
    # All parts play the same bars at the same times, so the first part stands for all.
    bars = tuple(
        PlayedBar(measure_index=played.measure_index, start=played.start, length=played.length)
        for played in played_measures_of(part=score.parts[0], measure_order=measure_order)
    )
    return Playback(quarter_notes_per_minute=quarter_notes_per_minute, lines=lines, bars=bars)


def _played_lines_of(*, part: Part, measure_order: tuple[int, ...]) -> tuple[PlayedLine, ...]:
    return tuple(
        PlayedLine(
            part_id=part.element_id,
            part_name=part.name,
            voice_number=voice_line.voice_number,
            notes=tuple(_played_note(note) for note in voice_line.notes),
        )
        for voice_line in sounding_voice_lines(part, measure_order=measure_order)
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

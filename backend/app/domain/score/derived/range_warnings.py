"""Whether a voice or instrument can still sing or play its notes."""

from collections.abc import Sequence

from app.domain.score.basics.pitch import Pitch, semitones_above_c0
from app.domain.score.instruments.instrument_ranges import INSTRUMENT_RANGES
from app.domain.score.instruments.transposition import concert_pitch
from app.domain.score.instruments.voice_type import USUAL_VOICE_RANGES, VoiceRange
from app.domain.score.model.events import notes_of_event
from app.domain.score.model.measure import events_of_measure
from app.domain.score.model.part_voice_types import voice_types_of_part
from app.domain.score.model.score import Part, Score


def range_warnings(score: Score) -> tuple[str, ...]:
    """A part is warned about if a note sounds above or below what its singer or player reaches.

    Args:
        score: The score as it would be printed.

    Returns:
        One sentence per part and direction, such as "Soprano goes up to C6, ..."; parts whose
        voice or instrument is unknown are not checked.
    """
    warnings: list[str] = []
    for part in score.parts:
        warnings.extend(_warnings_of_part(part))
    return tuple(warnings)


def _warnings_of_part(part: Part) -> list[str]:
    usual_ranges = _usual_ranges(part)
    pitches = _sounding_pitches(part)
    if not usual_ranges or not pitches:
        return []
    lowest = min(pitches, key=semitones_above_c0)
    highest = max(pitches, key=semitones_above_c0)
    warnings: list[str] = []
    # A part two voices share is out of range only where neither of them reaches.
    if all(usual_range.is_above(highest) for usual_range in usual_ranges):
        warnings.append(f"{part.name} goes up to {_name(highest)}, above its usual range.")
    if all(usual_range.is_below(lowest) for usual_range in usual_ranges):
        warnings.append(f"{part.name} goes down to {_name(lowest)}, below its usual range.")
    return warnings


def _usual_ranges(part: Part) -> Sequence[VoiceRange]:
    """What the part's instrument plays, or else what its voices sing."""
    if part.instrument is not None:
        instrument_range = INSTRUMENT_RANGES.get(part.instrument)
        return () if instrument_range is None else (instrument_range,)
    return [USUAL_VOICE_RANGES[voice_type] for voice_type in voice_types_of_part(part)]


def _sounding_pitches(part: Part) -> list[Pitch]:
    pitches: list[Pitch] = []
    for measure in part.measures:
        for event in events_of_measure(measure):
            for note in notes_of_event(event):
                pitches.append(concert_pitch(note.pitch, transposition=part.transposition))
    return pitches


def _name(pitch: Pitch) -> str:
    signs = {-2: "𝄫", -1: "♭", 0: "", 1: "♯", 2: "𝄪"}
    return f"{pitch.step.value}{signs[pitch.alteration]}{pitch.octave}"

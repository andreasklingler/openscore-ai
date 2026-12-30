"""Whether a voice or instrument can still sing or play its notes."""

from collections.abc import Set
from dataclasses import dataclass
from itertools import chain

from app.domain.score.basics.instrument import Instrument
from app.domain.score.basics.pitch import Pitch, semitones_above_c0
from app.domain.score.instruments.instrument_ranges import INSTRUMENT_RANGES, may_sound_otherwise
from app.domain.score.instruments.transposition import concert_pitch
from app.domain.score.instruments.voice_type import USUAL_VOICE_RANGES, VoiceRange, VoiceType
from app.domain.score.model.events import notes_of_event
from app.domain.score.model.measure import Voice
from app.domain.score.model.part_voice_types import voice_type_of_voice_line
from app.domain.score.model.score import Part, Score


@dataclass(frozen=True, slots=True, kw_only=True)
class _RangedNotes:
    """The notes one singer or player has to reach, as they sound."""

    name: str
    usual_range: VoiceRange
    pitches: tuple[Pitch, ...]


def range_warnings(score: Score) -> tuple[str, ...]:
    """A singer or player is warned if a note sounds above or below what they reach.

    Args:
        score: The score as it would be printed.

    Returns:
        One sentence per voice and direction, such as "Soprano goes up to C6, ..."; voices and
        instruments that are unknown are not checked.
    """
    warnings: list[str] = []
    for part in score.parts:
        for ranged_notes in _ranged_notes_of_part(part):
            warnings.extend(_warnings_of_notes(ranged_notes))
    return tuple(warnings)


def _ranged_notes_of_part(part: Part) -> list[_RangedNotes]:
    if part.instrument is None:
        return _sung_notes(part)
    return _played_notes(part=part, instrument=part.instrument)


def _played_notes(*, part: Part, instrument: Instrument) -> list[_RangedNotes]:
    instrument_range = INSTRUMENT_RANGES.get(instrument)
    is_sound_unknown = may_sound_otherwise(instrument=instrument, transposition=part.transposition)
    if instrument_range is None or is_sound_unknown:
        return []
    pitches = _sounding_pitches(part=part, voice_numbers=_voice_numbers(part))
    return [_RangedNotes(name=part.name, usual_range=instrument_range, pitches=pitches)]


def _sung_notes(part: Part) -> list[_RangedNotes]:
    """Each voice type of the part has its own range and its own notes."""
    voice_numbers_by_type: dict[VoiceType, set[int]] = {}
    for voice_number in sorted(_voice_numbers(part)):
        voice_type = voice_type_of_voice_line(part=part, voice_number=voice_number)
        if voice_type is not None:
            voice_numbers_by_type.setdefault(voice_type, set()).add(voice_number)
    is_shared = len(voice_numbers_by_type) > 1
    return [
        _RangedNotes(
            name=f"The {voice_type.value} in {part.name}" if is_shared else part.name,
            usual_range=USUAL_VOICE_RANGES[voice_type],
            pitches=_sounding_pitches(part=part, voice_numbers=voice_numbers),
        )
        for voice_type, voice_numbers in voice_numbers_by_type.items()
    ]


def _voice_numbers(part: Part) -> frozenset[int]:
    return frozenset(voice.voice_number for voice in _voices_of_part(part))


def _voices_of_part(part: Part) -> list[Voice]:
    """The voices of every measure, one after the other."""
    return list(chain.from_iterable(measure.voices for measure in part.measures))


def _sounding_pitches(*, part: Part, voice_numbers: Set[int]) -> tuple[Pitch, ...]:
    voices = [voice for voice in _voices_of_part(part) if voice.voice_number in voice_numbers]
    events = chain.from_iterable(voice.events for voice in voices)
    notes = chain.from_iterable(notes_of_event(event) for event in events)
    return tuple(concert_pitch(note.pitch, transposition=part.transposition) for note in notes)


def _warnings_of_notes(ranged_notes: _RangedNotes) -> list[str]:
    # A voice of nothing but rests reaches everything.
    if not ranged_notes.pitches:
        return []
    lowest = min(ranged_notes.pitches, key=semitones_above_c0)
    highest = max(ranged_notes.pitches, key=semitones_above_c0)
    warnings: list[str] = []
    if ranged_notes.usual_range.is_above(highest):
        warnings.append(f"{ranged_notes.name} goes up to {_name(highest)}, above its usual range.")
    if ranged_notes.usual_range.is_below(lowest):
        warnings.append(f"{ranged_notes.name} goes down to {_name(lowest)}, below its usual range.")
    return warnings


def _name(pitch: Pitch) -> str:
    signs = {-2: "𝄫", -1: "♭", 0: "", 1: "♯", 2: "𝄪"}
    return f"{pitch.step.value}{signs[pitch.alteration]}{pitch.octave}"

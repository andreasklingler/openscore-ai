"""Transposing instruments: how far what is played lies from what is written.

A clarinet in B flat that reads a C sounds a B flat. The score keeps the written pitch, as on
the sheet; playback and checks that compare parts ask for the concert pitch.
"""

from dataclasses import dataclass

from app.domain.score.pitch import (
    ALLOWED_ALTERATIONS,
    ALLOWED_OCTAVES,
    Pitch,
    Step,
    semitones_above_c0,
)
from app.domain.validation import InvalidDomainValueError, require_int_in_range

ALLOWED_DIATONIC_STEPS = range(-14, 15)
"""Up to two octaves either way, counted in letter names."""

ALLOWED_SEMITONES = range(-24, 25)
"""Up to two octaves either way."""

_STEPS = tuple(Step)
_STEPS_PER_OCTAVE = len(_STEPS)
_SEMITONES_PER_OCTAVE = 12


@dataclass(frozen=True, slots=True, kw_only=True)
class Transposition:
    """The interval from written to concert pitch.

    Both numbers are needed to spell a note: C down to B flat is one letter and two semitones.

    Attributes:
        diatonic_steps: Letter names up (positive) or down (negative), -14 to 14.
        semitones: Semitones up or down, -24 to 24.
    """

    diatonic_steps: int
    semitones: int

    def __post_init__(self) -> None:
        """Check the ranges and that the interval changes something."""
        require_int_in_range(
            field_name="diatonic_steps",
            value=self.diatonic_steps,
            allowed_values=ALLOWED_DIATONIC_STEPS,
        )
        require_int_in_range(
            field_name="semitones", value=self.semitones, allowed_values=ALLOWED_SEMITONES
        )
        if self.diatonic_steps == 0 and self.semitones == 0:
            message = "a part that does not transpose has no transposition"
            raise InvalidDomainValueError(message)


def concert_pitch(pitch: Pitch, *, transposition: Transposition | None) -> Pitch:
    """Return the pitch that sounds when a part reads a written pitch.

    Args:
        pitch: The written pitch.
        transposition: The part's transposition, or None for a part that sounds as written.

    Returns:
        The concert pitch, spelled by the interval. Where that needs more than a double sharp
        or flat, the next letter name is used; a result outside the octaves 0 to 9 is moved
        into them, so a misread note can't stop an export.
    """
    if transposition is None:
        return pitch
    written_position = pitch.octave * _STEPS_PER_OCTAVE + _STEPS.index(pitch.step)
    position = written_position + transposition.diatonic_steps
    semitones = semitones_above_c0(pitch) + transposition.semitones
    spelled = _spelled_pitch(position=position, semitones=semitones)
    while spelled.alteration not in ALLOWED_ALTERATIONS:
        position += 1 if spelled.alteration > 0 else -1
        spelled = _spelled_pitch(position=position, semitones=semitones)
    octave = min(max(spelled.octave, ALLOWED_OCTAVES[0]), ALLOWED_OCTAVES[-1])
    return Pitch(step=spelled.step, alteration=spelled.alteration, octave=octave)


@dataclass(frozen=True, slots=True, kw_only=True)
class _SpelledPitch:
    """A pitch that may still need more accidentals or octaves than `Pitch` allows."""

    step: Step
    alteration: int
    octave: int


def _spelled_pitch(*, position: int, semitones: int) -> _SpelledPitch:
    """Spell a height in semitones on the letter at a position counted in letters from C0."""
    octave, step_index = divmod(position, _STEPS_PER_OCTAVE)
    step = _STEPS[step_index]
    natural_semitones = _natural_semitones(step=step, octave=octave)
    return _SpelledPitch(step=step, alteration=semitones - natural_semitones, octave=octave)


def _natural_semitones(*, step: Step, octave: int) -> int:
    semitones_in_first_octave = semitones_above_c0(Pitch(step=step, alteration=0, octave=0))
    return semitones_in_first_octave + octave * _SEMITONES_PER_OCTAVE

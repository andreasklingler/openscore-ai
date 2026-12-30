"""Transposing instruments: how far what is played lies from what is written.

A clarinet in B flat that reads a C sounds a B flat. The score keeps the written pitch, as on
the sheet; playback and checks that compare parts ask for the concert pitch.
"""

from dataclasses import dataclass

from app.domain.score.basics.pitch import (
    ALLOWED_ALTERATIONS,
    ALLOWED_OCTAVES,
    Pitch,
    Step,
    semitones_above_c0,
)
from app.domain.shared.validation import InvalidDomainValueError, require_int_in_range

ALLOWED_DIATONIC_STEPS = range(-14, 15)
"""Up to two octaves either way, counted in letter names."""

_MAJOR_OR_PERFECT_SEMITONES = (0, 2, 4, 5, 7, 9, 11)
"""The size of the unison, second, third, ... seventh that is major or perfect."""

_PERFECT_STEPS = frozenset({0, 3, 4})
"""Unison, fourth and fifth, which have no minor form."""

_STEPS = tuple(Step)
_FIFTHS_PER_LETTER = 12
_FIFTHS_PER_SEMITONE = 7
_STEPS_PER_OCTAVE = len(_STEPS)
_SEMITONES_PER_OCTAVE = 12


@dataclass(frozen=True, slots=True, kw_only=True)
class Transposition:
    """The interval from written to concert pitch.

    Both numbers are needed to spell a note: C down to B flat is one letter and two semitones.

    Attributes:
        diatonic_steps: Letter names up (positive) or down (negative), -14 to 14.
        semitones: Semitones up or down. Together with the steps a perfect, major or minor
            interval, as every instrument's is; MusicXML export relies on that.
    """

    diatonic_steps: int
    semitones: int

    def __post_init__(self) -> None:
        """Check that the interval is a usual one and changes something."""
        require_int_in_range(
            field_name="diatonic_steps",
            value=self.diatonic_steps,
            allowed_values=ALLOWED_DIATONIC_STEPS,
        )
        if self.semitones not in _usual_semitones(self.diatonic_steps):
            message = (
                "a transposition must be a perfect, major or minor interval, "
                f"got {self.diatonic_steps} steps and {self.semitones} semitones"
            )
            raise InvalidDomainValueError(message)
        if self.diatonic_steps == 0 and self.semitones == 0:
            message = "a part that does not transpose has no transposition"
            raise InvalidDomainValueError(message)


def fifths_shift(transposition: Transposition) -> int:
    """How far a transposition moves a key signature along the circle of fifths.

    Positive is towards sharps: a part that is written in C and sounds in B flat shifts by -2.
    """
    fifths_per_semitone = 7
    fifths_per_letter_name = 12
    return (
        transposition.semitones * fifths_per_semitone
        - transposition.diatonic_steps * fifths_per_letter_name
    )


def _usual_semitones(diatonic_steps: int) -> tuple[int, ...]:
    """The semitones an interval of so many letter names has when perfect, major or minor."""
    octaves, steps_above_octave = divmod(abs(diatonic_steps), _STEPS_PER_OCTAVE)
    largest = octaves * _SEMITONES_PER_OCTAVE + _MAJOR_OR_PERFECT_SEMITONES[steps_above_octave]
    sizes = (largest,) if steps_above_octave in _PERFECT_STEPS else (largest - 1, largest)
    direction = -1 if diatonic_steps < 0 else 1
    return tuple(direction * size for size in sizes)


def written_key_offset(transposition: Transposition | None) -> int:
    """How many sharps a part writes more than sounds: 2 for a trumpet in B flat."""
    if transposition is None:
        return 0
    # On the circle of fifths each letter an interval goes up adds 12 and each semitone takes
    # away 7. What a part writes goes the other way than what it sounds.
    return (
        _FIFTHS_PER_LETTER * transposition.diatonic_steps
        - _FIFTHS_PER_SEMITONE * transposition.semitones
    )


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
    interval = Interval(
        diatonic_steps=transposition.diatonic_steps, semitones=transposition.semitones
    )
    return moved_pitch(pitch, interval=interval)


@dataclass(frozen=True, slots=True, kw_only=True)
class Interval:
    """How far a note is moved, in letter names and in semitones.

    Unlike a `Transposition` of an instrument, any interval: a transposed piece may need an
    augmented or diminished one to stay in a readable key.
    """

    diatonic_steps: int
    semitones: int


def moved_pitch(pitch: Pitch, *, interval: Interval) -> Pitch:
    """Return a pitch moved by an interval, spelled by it.

    Where that needs more than a double sharp or flat, the next letter name is used; a result
    outside the octaves 0 to 9 is moved into them, so a misread note can't stop an export.
    """
    position_before = pitch.octave * _STEPS_PER_OCTAVE + _STEPS.index(pitch.step)
    position = position_before + interval.diatonic_steps
    semitones = semitones_above_c0(pitch) + interval.semitones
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

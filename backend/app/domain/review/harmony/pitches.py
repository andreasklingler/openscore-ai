"""Small questions about pitches that the harmony checks share."""

from app.domain.review.harmony.chords import (
    PITCH_CLASSES_PER_OCTAVE,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
    semitones_above_c0,
)

_STEPS = tuple(Step)


def pitch_class(pitch: Pitch) -> int:
    """The semitones above C within the octave."""
    return semitones_above_c0(pitch) % PITCH_CLASSES_PER_OCTAVE


def is_step(*, first: Pitch, second: Pitch) -> bool:
    """Whether the two pitches are neighbouring letter names."""
    return abs(letter_position(first) - letter_position(second)) == 1


def letter_position(pitch: Pitch) -> int:
    """Letter names counted from C0, so that neighbouring names differ by one."""
    return pitch.octave * len(_STEPS) + _STEPS.index(pitch.step)

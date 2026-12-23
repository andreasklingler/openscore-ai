"""Small questions about pitches that the harmony checks share."""

from app.domain.review.harmony.chords import PITCH_CLASSES_PER_OCTAVE
from app.domain.score.pitch import Pitch, Step, semitones_above_c0

_STEPS = tuple(Step)


def pitch_class(pitch: Pitch) -> int:
    """The semitones above C within the octave."""
    return semitones_above_c0(pitch) % PITCH_CLASSES_PER_OCTAVE


def is_step(*, first: Pitch, second: Pitch) -> bool:
    """Whether the two pitches are neighbouring letter names."""
    return abs(_letter_position(first) - _letter_position(second)) == 1


def _letter_position(pitch: Pitch) -> int:
    return pitch.octave * len(_STEPS) + _STEPS.index(pitch.step)

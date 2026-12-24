import pytest

from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.instruments.transposition import Transposition, concert_pitch, fifths_shift

B_FLAT_DOWN = Transposition(diatonic_steps=-1, semitones=-2)
HORN_IN_F = Transposition(diatonic_steps=-4, semitones=-7)
OCTAVE_UP = Transposition(diatonic_steps=7, semitones=12)
MINOR_THIRD_UP = Transposition(diatonic_steps=2, semitones=3)


def pitch(step: Step, octave: int, alteration: int = 0) -> Pitch:
    return Pitch(step=step, alteration=alteration, octave=octave)


@pytest.mark.parametrize(
    ("written", "transposition", "sounding"),
    [
        (pitch(Step.C, 5), B_FLAT_DOWN, pitch(Step.B, 4, -1)),
        (pitch(Step.F, 4, 1), B_FLAT_DOWN, pitch(Step.E, 4)),
        (pitch(Step.C, 5), HORN_IN_F, pitch(Step.F, 4)),
        (pitch(Step.B, 4), HORN_IN_F, pitch(Step.E, 4)),
        (pitch(Step.D, 5), OCTAVE_UP, pitch(Step.D, 6)),
        (pitch(Step.A, 4), MINOR_THIRD_UP, pitch(Step.C, 5)),
    ],
)
def test_concert_pitch_is_spelled_by_the_interval(
    written: Pitch, transposition: Transposition, sounding: Pitch
) -> None:
    assert concert_pitch(written, transposition=transposition) == sounding


def test_a_part_that_does_not_transpose_sounds_as_written() -> None:
    written = pitch(Step.G, 4, 1)

    assert concert_pitch(written, transposition=None) == written


@pytest.mark.parametrize(
    ("transposition", "shift"),
    [(B_FLAT_DOWN, -2), (HORN_IN_F, -1), (OCTAVE_UP, 0), (MINOR_THIRD_UP, -3)],
)
def test_a_transposition_moves_the_key_along_the_circle_of_fifths(
    transposition: Transposition, shift: int
) -> None:
    assert fifths_shift(transposition) == shift

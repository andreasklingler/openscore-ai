import pytest

from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.instruments.transposition import (
    Transposition,
    concert_pitch,
    fifths_shift,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)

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


def test_a_spelling_beyond_a_double_flat_takes_the_next_letter() -> None:
    written = pitch(Step.F, 4, -2)

    sounding = concert_pitch(written, transposition=B_FLAT_DOWN)

    # E triple flat would be needed; it sounds like D flat.
    assert sounding == pitch(Step.D, 4, -1)


def test_a_note_pushed_below_the_lowest_octave_stays_in_it() -> None:
    sounding = concert_pitch(pitch(Step.C, 0), transposition=B_FLAT_DOWN)

    assert sounding == pitch(Step.B, 0, -1)


def test_an_interval_of_nothing_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError):
        Transposition(diatonic_steps=0, semitones=0)


@pytest.mark.parametrize(
    ("diatonic_steps", "semitones"), [(15, 26), (0, -1), (6, 12), (7, 11), (1, -2), (-4, -6)]
)
def test_only_perfect_major_and_minor_intervals_up_to_two_octaves_are_accepted(
    diatonic_steps: int, semitones: int
) -> None:
    with pytest.raises(InvalidDomainValueError):
        Transposition(diatonic_steps=diatonic_steps, semitones=semitones)


@pytest.mark.parametrize(
    ("transposition", "shift"),
    [(B_FLAT_DOWN, -2), (HORN_IN_F, -1), (OCTAVE_UP, 0), (MINOR_THIRD_UP, -3)],
)
def test_a_transposition_moves_the_key_along_the_circle_of_fifths(
    transposition: Transposition, shift: int
) -> None:
    assert fifths_shift(transposition) == shift

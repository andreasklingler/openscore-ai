import pytest

from app.domain.score.pitch import Pitch, Step
from app.domain.validation import InvalidDomainValueError


@pytest.mark.parametrize("alteration", [-2, -1, 0, 1, 2])
def test_pitch_accepts_double_flat_to_double_sharp(alteration: int) -> None:
    pitch = Pitch(step=Step.D, alteration=alteration, octave=4)

    assert pitch.alteration == alteration


@pytest.mark.parametrize("alteration", [-3, 3])
def test_pitch_rejects_alteration_beyond_double_flat_or_double_sharp(alteration: int) -> None:
    with pytest.raises(InvalidDomainValueError, match="alteration"):
        Pitch(step=Step.D, alteration=alteration, octave=4)


def test_pitch_keeps_enharmonic_spellings_apart() -> None:
    f_sharp = Pitch(step=Step.F, alteration=1, octave=4)
    g_flat = Pitch(step=Step.G, alteration=-1, octave=4)

    assert f_sharp != g_flat


@pytest.mark.parametrize("octave", [0, 9])
def test_pitch_accepts_octaves_zero_to_nine(octave: int) -> None:
    pitch = Pitch(step=Step.C, alteration=0, octave=octave)

    assert pitch.octave == octave


@pytest.mark.parametrize("octave", [-1, 10])
def test_pitch_rejects_octave_outside_zero_to_nine(octave: int) -> None:
    with pytest.raises(InvalidDomainValueError, match="octave"):
        Pitch(step=Step.C, alteration=0, octave=octave)

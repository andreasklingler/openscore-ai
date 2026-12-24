import pytest

from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.instruments.voice_type import (
    USUAL_VOICE_RANGES,
    VoiceRange,
    VoiceType,
    voice_type_from_part_name,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)

C_4 = Pitch(step=Step.C, alteration=0, octave=4)
G_3 = Pitch(step=Step.G, alteration=0, octave=3)
F_SHARP_3 = Pitch(step=Step.F, alteration=1, octave=3)
C_6 = Pitch(step=Step.C, alteration=0, octave=6)
C_SHARP_6 = Pitch(step=Step.C, alteration=1, octave=6)


@pytest.mark.parametrize(
    ("part_name", "expected_voice_type"),
    [
        ("Soprano", VoiceType.SOPRANO),
        ("Sopran", VoiceType.SOPRANO),
        ("S.", VoiceType.SOPRANO),
        ("Soprano 2", VoiceType.SOPRANO),
        ("ALTO", VoiceType.ALTO),
        ("Alt", VoiceType.ALTO),
        ("A", VoiceType.ALTO),
        ("Tenor I", VoiceType.TENOR),
        ("T.", VoiceType.TENOR),
        ("Bass", VoiceType.BASS),
        ("Baß", VoiceType.BASS),
        ("  b.  ", VoiceType.BASS),
    ],
)
def test_voice_type_is_recognised_from_the_first_word_of_the_part_name(
    part_name: str, expected_voice_type: VoiceType
) -> None:
    voice_type = voice_type_from_part_name(part_name)

    assert voice_type == expected_voice_type


@pytest.mark.parametrize("part_name", ["Melody", "Part 1", "Bariton", "Sopranino", "", "   "])
def test_names_without_a_voice_type_have_none(part_name: str) -> None:
    voice_type = voice_type_from_part_name(part_name)

    assert voice_type is None


def test_voice_range_includes_both_ends() -> None:
    soprano_range = USUAL_VOICE_RANGES[VoiceType.SOPRANO]

    assert not soprano_range.is_below(G_3)
    assert not soprano_range.is_above(C_6)
    assert soprano_range.is_below(F_SHARP_3)
    assert soprano_range.is_above(C_SHARP_6)


def test_every_voice_type_has_a_usual_range() -> None:
    assert set(USUAL_VOICE_RANGES) == set(VoiceType)


def test_upside_down_voice_range_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="highest must not be below lowest"):
        VoiceRange(lowest=C_6, highest=C_4)

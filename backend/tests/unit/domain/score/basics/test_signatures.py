from fractions import Fraction

import pytest

from app.domain.score.basics.signatures import Clef, KeySignature, TimeSignature
from app.domain.shared.validation import InvalidDomainValueError


@pytest.mark.parametrize("beat_unit", [0, 3, 128])
def test_time_signature_rejects_beat_unit_that_is_no_note_value(beat_unit: int) -> None:
    with pytest.raises(InvalidDomainValueError, match="beat_unit"):
        TimeSignature(beats=3, beat_unit=beat_unit)


@pytest.mark.parametrize("fifths", [-7, 0, 7])
def test_key_signature_accepts_up_to_seven_sharps_or_flats(fifths: int) -> None:
    key_signature = KeySignature(fifths=fifths)

    assert key_signature.fifths == fifths


@pytest.mark.parametrize("fifths", [-8, 8])
def test_key_signature_rejects_more_than_seven_sharps_or_flats(fifths: int) -> None:
    with pytest.raises(InvalidDomainValueError, match="fifths"):
        KeySignature(fifths=fifths)


def test_clef_values_are_the_serialised_names_from_the_spec() -> None:
    clef_values = [clef.value for clef in Clef]

    assert clef_values == ["treble", "bass", "alto", "tenor", "treble_octave_down"]


def test_measure_length_of_three_four_is_three_quarters() -> None:
    assert TimeSignature(beats=3, beat_unit=4).measure_length() == Fraction(3, 4)

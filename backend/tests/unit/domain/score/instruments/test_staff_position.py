import pytest

from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.signatures import Clef, KeySignature
from app.domain.score.instruments.staff_position import (
    pitch_at_staff_position,
    staff_position,
)

MIDDLE_C = Pitch(step=Step.C, alteration=0, octave=4)
C_SHARP_4 = Pitch(step=Step.C, alteration=1, octave=4)
E_4 = Pitch(step=Step.E, alteration=0, octave=4)
F_5 = Pitch(step=Step.F, alteration=0, octave=5)
G_2 = Pitch(step=Step.G, alteration=0, octave=2)


@pytest.mark.parametrize(
    ("pitch", "clef", "expected_position"),
    [
        (E_4, Clef.TREBLE, 0),
        (F_5, Clef.TREBLE, 8),
        (MIDDLE_C, Clef.TREBLE, -2),
        (G_2, Clef.BASS, 0),
        (MIDDLE_C, Clef.BASS, 10),
        (MIDDLE_C, Clef.ALTO, 4),
        (MIDDLE_C, Clef.TENOR, 6),
    ],
)
def test_staff_position_counts_steps_above_the_bottom_line(
    pitch: Pitch, clef: Clef, expected_position: int
) -> None:
    position = staff_position(pitch=pitch, clef=clef)

    assert position == expected_position


def test_treble_octave_down_places_sounding_pitches_an_octave_higher_on_the_staff() -> None:
    position = staff_position(pitch=MIDDLE_C, clef=Clef.TREBLE_OCTAVE_DOWN)

    # Sounding C4 is written C5, in the third space of the treble staff.
    assert position == 5


@pytest.mark.parametrize(
    ("position", "key_fifths", "expected_pitch"),
    [
        (4, -1, Pitch(step=Step.B, alteration=-1, octave=4)),
        (-2, 2, C_SHARP_4),
        (-2, -1, MIDDLE_C),
    ],
)
def test_pitch_at_staff_position_takes_the_alteration_from_the_key(
    position: int, key_fifths: int, expected_pitch: Pitch
) -> None:
    key_signature = KeySignature(fifths=key_fifths)
    clef = Clef.TREBLE

    pitch = pitch_at_staff_position(position=position, clef=clef, key_signature=key_signature)

    assert pitch == expected_pitch
    assert staff_position(pitch=pitch, clef=clef) == position

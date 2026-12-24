import pytest

from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.signatures import (
    Clef,
    KeySignature,
)
from app.domain.score.instruments.staff_position import (
    alteration_in_key,
    ledger_lines_outside_staff,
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


def test_staff_position_ignores_the_alteration() -> None:
    position = staff_position(pitch=C_SHARP_4, clef=Clef.TREBLE)

    assert position == -2


def test_treble_octave_down_places_sounding_pitches_an_octave_higher_on_the_staff() -> None:
    position = staff_position(pitch=MIDDLE_C, clef=Clef.TREBLE_OCTAVE_DOWN)

    # Sounding C4 is written C5, in the third space of the treble staff.
    assert position == 5


@pytest.mark.parametrize(
    ("position", "expected_ledger_lines"),
    [
        (0, 0),
        (4, 0),
        (8, 0),
        (9, 0),
        (10, 1),
        (11, 1),
        (20, 6),
        (-1, 0),
        (-2, 1),
        (-12, 6),
    ],
)
def test_ledger_lines_outside_staff_counts_every_second_step_beyond_the_outer_lines(
    position: int, expected_ledger_lines: int
) -> None:
    ledger_lines = ledger_lines_outside_staff(position)

    assert ledger_lines == expected_ledger_lines


@pytest.mark.parametrize(
    ("position", "clef", "expected_pitch"),
    [
        (0, Clef.TREBLE, E_4),
        (-2, Clef.TREBLE, MIDDLE_C),
        (8, Clef.TREBLE, F_5),
        (0, Clef.BASS, G_2),
        (0, Clef.TREBLE_OCTAVE_DOWN, Pitch(step=Step.E, alteration=0, octave=3)),
    ],
)
def test_pitch_at_staff_position_reverses_staff_position(
    position: int, clef: Clef, expected_pitch: Pitch
) -> None:
    pitch = pitch_at_staff_position(position=position, clef=clef, key_signature=None)

    assert pitch == expected_pitch
    assert staff_position(pitch=pitch, clef=clef) == position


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


@pytest.mark.parametrize(
    ("step", "key_fifths", "expected_alteration"),
    [
        (Step.F, 1, 1),
        (Step.C, 1, 0),
        (Step.B, 7, 1),
        (Step.B, -1, -1),
        (Step.E, -1, 0),
        (Step.D, -4, -1),
        (Step.G, -4, 0),
        (Step.F, -7, -1),
        (Step.F, 0, 0),
    ],
)
def test_alteration_in_key_follows_the_order_of_sharps_and_flats(
    step: Step, key_fifths: int, expected_alteration: int
) -> None:
    key_signature = KeySignature(fifths=key_fifths)

    assert alteration_in_key(step=step, key_signature=key_signature) == expected_alteration


def test_no_key_signature_alters_nothing() -> None:
    assert alteration_in_key(step=Step.B, key_signature=None) == 0

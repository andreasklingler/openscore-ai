import pytest

from app.domain.score.pitch import Pitch, Step
from app.domain.score.signatures import Clef
from app.domain.score.staff_position import ledger_lines_outside_staff, staff_position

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

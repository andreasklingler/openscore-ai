import numpy as np
import pytest

from app.imaging.pixels.staff_lines import (
    Staff,
)

SLANTED_STAFF = Staff(
    sample_xs=(100.0, 200.0, 400.0),
    line_ys=(
        (10.0, 20.0, 30.0, 40.0, 50.0),
        (13.0, 23.0, 33.0, 43.0, 53.0),
        (11.0, 21.0, 31.0, 41.0, 51.0),
    ),
)


@pytest.mark.parametrize("x", [0.0, 100.0, 133.3, 200.0, 317.0, 400.0, 900.0])
def test_line_heights_are_read_between_the_samples_and_held_beyond_them(x: float) -> None:
    top_line_ys = [line_ys[0] for line_ys in SLANTED_STAFF.line_ys]

    top_line_y = SLANTED_STAFF.line_ys_at(x)[0]

    assert top_line_y == pytest.approx(float(np.interp(x, SLANTED_STAFF.sample_xs, top_line_ys)))

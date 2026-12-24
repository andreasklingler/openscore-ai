"""Where a staff's lines run, column by column, for measuring around them.

Page layout and bar line finding both read heights along a staff's lines and look for leaning
hand-drawn strokes, so these helpers live here.
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.imaging.pixels.page_pixels import (
    InkMask,
)
from app.imaging.pixels.staff_lines import (
    Staff,
)

MINIMUM_SAMPLES_FOR_SLOPE = 2
"""Beyond its samples a staff keeps the slant of its samples; one sample gives no slant."""


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffExtent:
    """The columns a staff's lines cover, in pixels, both ends included."""

    left: int
    right: int


@dataclass(frozen=True, slots=True, kw_only=True)
class PlacedStaff:
    """A staff with the columns its lines cover."""

    staff: Staff
    extent: StaffExtent


def line_ys_at(*, staff: Staff, line_index: int, xs: NDArray[np.float64]) -> NDArray[np.float64]:
    """The height of one staff line at each x.

    Between the staff's samples, read in between; beyond them, continued along the straight
    line through all samples, because the samples often stop short of the staff's ends and
    slanted lines keep their slant there.
    """
    sample_xs = np.array(staff.sample_xs, dtype=np.float64)
    sample_ys = np.array([line_ys[line_index] for line_ys in staff.line_ys], dtype=np.float64)
    line_ys = np.interp(xs, sample_xs, sample_ys)
    if sample_xs.size < MINIMUM_SAMPLES_FOR_SLOPE:
        return line_ys
    slope, _ = np.polyfit(sample_xs, sample_ys, deg=1)
    left_of_samples = xs < sample_xs[0]
    right_of_samples = xs > sample_xs[-1]
    line_ys[left_of_samples] = sample_ys[0] + slope * (xs[left_of_samples] - sample_xs[0])
    line_ys[right_of_samples] = sample_ys[-1] + slope * (xs[right_of_samples] - sample_xs[-1])
    return line_ys


def line_rows_at(*, staff: Staff, line_index: int, columns: NDArray[np.int64]) -> NDArray[np.int64]:
    """The row of one staff line at each column."""
    line_ys = line_ys_at(staff=staff, line_index=line_index, xs=columns.astype(np.float64))
    return np.rint(line_ys).astype(np.int64)


def ink_with_neighbour_columns(
    *, ink: InkMask, columns: NDArray[np.int64], half_width: int
) -> InkMask:
    """For each of the columns, whether it or a column up to `half_width` away has ink.

    Hand-drawn strokes lean, so a stroke drifting a little sideways still fills one column.
    """
    last_column = ink.shape[1] - 1
    widened_ink = np.zeros((ink.shape[0], columns.size), dtype=np.bool_)
    for column_offset in range(-half_width, half_width + 1):
        shifted_columns = np.clip(columns + column_offset, 0, last_column)
        widened_ink |= ink[:, shifted_columns]
    return widened_ink


def line_gap(staff: Staff) -> float:
    """The staff's usual distance between two neighbouring lines (a staff space), in pixels."""
    return float(np.median([staff.line_gap_at(x) for x in staff.sample_xs]))


def staff_space_between(*, upper: PlacedStaff, lower: PlacedStaff) -> float:
    """The mean staff space of two staves, in pixels."""
    return (line_gap(upper.staff) + line_gap(lower.staff)) / 2


@dataclass(frozen=True, slots=True, kw_only=True)
class ColumnRange:
    """A run of page columns, both ends included."""

    left: int
    right: int

    @property
    def width(self) -> int:
        """How many columns the range has."""
        return self.right - self.left + 1

    @property
    def center(self) -> int:
        """The middle column, rounded down."""
        return (self.left + self.right) // 2

    def columns(self) -> NDArray[np.int64]:
        """The range's columns, left to right."""
        return np.arange(self.left, self.right + 1, dtype=np.int64)

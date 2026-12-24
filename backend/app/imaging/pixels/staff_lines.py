"""Find the five-line staves on a page image.

Staff lines are the longest horizontal strokes on a page. The page is cut into vertical strips;
in each strip, rows where much of the strip is ink are staff line rows. Five rows with even gaps
form a staff. Lines on scanned or photographed pages are slightly slanted or curved, so each
staff keeps its line heights per strip and reads them in between by linear interpolation.
"""

import itertools
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.imaging.pixels.page_pixels import (
    InkMask,
)

LINES_PER_STAFF = 5
STRIP_COUNT = 12
"""How many vertical strips the page is cut into. More strips follow curved lines better."""

LINE_ROW_INK_SHARE = 0.35
"""A row is a staff line row where at least this share of the strip's width is ink."""

LINE_GAP_TOLERANCE = 0.2
"""A line belongs to a staff if it lies within this share of a staff space of where expected."""

MAXIMUM_LINE_THICKNESS_RATIO = 2
"""Runs thicker than this times the usual line are beams or thick strokes, not staff lines."""

MINIMUM_EXTRA_LINE_THICKNESS_PIXELS = 2
"""On thin-lined images a line may be this much thicker in places (slant, blur) and still count."""

MINIMUM_SAMPLES_FOR_STRAY_CHECK = 3
"""A straight line through fewer strips can't tell a stray strip from a good one."""

STRAY_STRIP_DEVIATION_IN_SPACES = 0.5
"""A strip whose bottom line is further than this share of a space off the line is stray."""

MINIMUM_LINE_GAP_PIXELS = 6
"""Gaps below this are one thick line seen as two, not a staff space."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Staff:
    """One five-line staff on a page.

    Attributes:
        sample_xs: The horizontal centers of the strips where the staff was found, in pixels,
            left to right.
        line_ys: For each sample, the heights of the five lines from top to bottom, in pixels.
    """

    sample_xs: tuple[float, ...]
    line_ys: tuple[tuple[float, ...], ...]

    def __post_init__(self) -> None:
        """Check that there is at least one sample and five line heights per sample."""
        if not self.sample_xs or len(self.line_ys) != len(self.sample_xs):
            message = "a staff needs one set of line heights per sample, at least one"
            raise ValueError(message)
        if any(len(line_ys) != LINES_PER_STAFF for line_ys in self.line_ys):
            message = "a staff has five lines per sample"
            raise ValueError(message)

    def line_ys_at(self, x: float) -> tuple[float, ...]:
        """The heights of the five lines at a horizontal position, top line first.

        Outside the sampled range the nearest sample is used.
        """
        # Plain Python, not numpy: checking a long score asks tens of thousands of times for
        # one position each, and building arrays for that is what takes the time.
        right = bisect_right(self.sample_xs, x)
        if right == 0:
            return self.line_ys[0]
        if right == len(self.sample_xs):
            return self.line_ys[-1]
        left = right - 1
        offset = x - self.sample_xs[left]
        width = self.sample_xs[right] - self.sample_xs[left]
        return tuple(
            (right_y - left_y) / width * offset + left_y
            for left_y, right_y in zip(self.line_ys[left], self.line_ys[right], strict=True)
        )

    def bottom_line_y_at(self, x: float) -> float:
        """The height of the bottom line at a horizontal position."""
        return self.line_ys_at(x)[-1]

    def line_gap_at(self, x: float) -> float:
        """The distance between two neighbouring lines (a staff space) at a horizontal position."""
        line_ys = self.line_ys_at(x)
        return (line_ys[-1] - line_ys[0]) / (LINES_PER_STAFF - 1)


@dataclass(frozen=True, slots=True, kw_only=True)
class LineRow:
    """A run of rows in a strip that are mostly ink: a staff line, or a beam or thick stroke.

    Attributes:
        center: The run's center height, in pixels.
        thickness: How many rows the run has.
    """

    center: float
    thickness: int


@dataclass(frozen=True, slots=True, kw_only=True)
class _StripStaves:
    """The staves seen in one vertical strip.

    Attributes:
        center_x: The strip's horizontal center, in pixels.
        staves: The five line heights of each staff in the strip, top to bottom.
    """

    center_x: float
    staves: tuple[tuple[float, ...], ...]


def find_staves(ink: InkMask) -> tuple[Staff, ...]:
    """Find every five-line staff on a page.

    Strips that see another number of staves than most strips (a title, a smudge, a staff that
    ends early) are left out for all staves. A strip whose lines for one staff lie off the line
    through the other strips (a beam taken for a staff line) is left out for that staff.

    Args:
        ink: The page's ink mask.

    Returns:
        The staves from top to bottom; empty if no strip shows a staff.
    """
    strips = _strips_with_staves(ink)
    staff_count_by_strip = [len(strip.staves) for strip in strips]
    usual_staff_count, _ = Counter(staff_count_by_strip).most_common(1)[0]
    if usual_staff_count == 0:
        return ()
    usual_strips = [strip for strip in strips if len(strip.staves) == usual_staff_count]
    staves: list[Staff] = []
    for staff_index in range(usual_staff_count):
        sample_xs = tuple(strip.center_x for strip in usual_strips)
        line_ys = tuple(strip.staves[staff_index] for strip in usual_strips)
        staff = Staff(sample_xs=sample_xs, line_ys=line_ys)
        consistent_staff = staff_without_stray_strips(staff)
        if consistent_staff is not None:
            staves.append(consistent_staff)
    return tuple(staves)


def staff_without_stray_strips(staff: Staff) -> Staff | None:
    """Leave out the strips whose bottom line lies off the straight line through most strips.

    A staff found one line too high or too low in a strip (a beam or long stroke just outside
    the staff taken for a line) is off by a whole staff space there. Slanted pages stay on the
    straight line, so they keep all strips.

    Args:
        staff: A staff with one sample per strip.

    Returns:
        The staff with the stray samples left out; unchanged if fewer than three samples; None
        if no sample lies on the line, so the staff is left out rather than guessed.
    """
    if len(staff.sample_xs) < MINIMUM_SAMPLES_FOR_STRAY_CHECK:
        return staff
    sample_xs = np.array(staff.sample_xs, dtype=np.float64)
    bottom_line_ys = np.array([line_ys[-1] for line_ys in staff.line_ys], dtype=np.float64)
    expected_bottom_line_ys = _robust_straight_line(xs=sample_xs, ys=bottom_line_ys)
    deviations = np.abs(bottom_line_ys - expected_bottom_line_ys)
    line_gaps = [(line_ys[-1] - line_ys[0]) / (LINES_PER_STAFF - 1) for line_ys in staff.line_ys]
    allowed_deviation = STRAY_STRIP_DEVIATION_IN_SPACES * float(np.median(line_gaps))
    kept_indexes = [
        index for index, deviation in enumerate(deviations) if deviation <= allowed_deviation
    ]
    if not kept_indexes:
        return None
    return Staff(
        sample_xs=tuple(staff.sample_xs[index] for index in kept_indexes),
        line_ys=tuple(staff.line_ys[index] for index in kept_indexes),
    )


def _robust_straight_line(
    *, xs: NDArray[np.float64], ys: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Fit a straight line that a few stray points can't pull away (Theil-Sen).

    The slope is the median of the slopes between all pairs of points, the offset the median
    of what is left. Unlike least squares, a minority of points one space off stays off.

    Returns:
        The line's height at each x.
    """
    pair_slopes = [
        (ys[second] - ys[first]) / (xs[second] - xs[first])
        for first, second in itertools.combinations(range(len(xs)), 2)
        if xs[second] != xs[first]
    ]
    slope = float(np.median(pair_slopes))
    offset = float(np.median(ys - slope * xs))
    return slope * xs + offset


def _strips_with_staves(ink: InkMask) -> list[_StripStaves]:
    page_width = ink.shape[1]
    strips: list[_StripStaves] = []
    for strip_index in range(STRIP_COUNT):
        left = page_width * strip_index // STRIP_COUNT
        right = page_width * (strip_index + 1) // STRIP_COUNT
        line_rows = thin_line_rows(staff_line_rows(ink=ink[:, left:right]))
        line_heights = [line_row.center for line_row in line_rows]
        strip_staves = tuple(staves_from_line_rows(line_heights))
        strips.append(_StripStaves(center_x=(left + right) / 2, staves=strip_staves))
    return strips


def staff_line_rows(ink: InkMask) -> list[LineRow]:
    """Find the runs of rows in a strip that are mostly ink.

    Args:
        ink: The ink mask of one vertical strip.

    Returns:
        The runs, top to bottom.
    """
    strip_width = ink.shape[1]
    ink_per_row: NDArray[np.int64] = ink.sum(axis=1)
    is_line_row = ink_per_row >= LINE_ROW_INK_SHARE * strip_width
    line_rows: list[LineRow] = []
    run_start: int | None = None
    for row_index, row_is_line in enumerate([*is_line_row.tolist(), False]):
        if row_is_line and run_start is None:
            run_start = row_index
        if not row_is_line and run_start is not None:
            line_row = LineRow(
                center=(run_start + row_index - 1) / 2, thickness=row_index - run_start
            )
            line_rows.append(line_row)
            run_start = None
    return line_rows


def thin_line_rows(line_rows: list[LineRow]) -> list[LineRow]:
    """Drop runs much thicker than the usual line: beams and other thick strokes.

    Staff lines are most of the runs, so the median thickness is a staff line's.

    Args:
        line_rows: The runs of one strip.

    Returns:
        The runs at most `MAXIMUM_LINE_THICKNESS_RATIO` times the median thickness.
    """
    if not line_rows:
        return []
    usual_thickness = float(np.median([line_row.thickness for line_row in line_rows]))
    maximum_thickness = max(
        MAXIMUM_LINE_THICKNESS_RATIO * usual_thickness,
        usual_thickness + MINIMUM_EXTRA_LINE_THICKNESS_PIXELS,
    )
    return [line_row for line_row in line_rows if line_row.thickness <= maximum_thickness]


def staves_from_line_rows(line_rows: list[float]) -> list[tuple[float, ...]]:
    """Group line heights into staves: five lines, each one staff space below the last.

    Beams, rests and thick notes also make rows that are mostly ink. They are skipped: a staff is
    found from its top line by looking for a line one usual gap further down, four times.

    Args:
        line_rows: Line heights, top to bottom.

    Returns:
        The five line heights of each staff, top to bottom.
    """
    line_gap = usual_line_gap(line_rows)
    if line_gap is None:
        return []
    tolerance = LINE_GAP_TOLERANCE * line_gap
    staves: list[tuple[float, ...]] = []
    used_rows: set[float] = set()
    for top_row in line_rows:
        if top_row in used_rows:
            continue
        staff_rows = [top_row]
        for _ in range(LINES_PER_STAFF - 1):
            next_row = _nearest_row(
                line_rows=line_rows, target=staff_rows[-1] + line_gap, tolerance=tolerance
            )
            if next_row is None:
                break
            staff_rows.append(next_row)
        if len(staff_rows) == LINES_PER_STAFF:
            staves.append(tuple(staff_rows))
            used_rows.update(staff_rows)
    return staves


def usual_line_gap(line_rows: list[float]) -> float | None:
    """The most common gap between neighbouring line rows: the staff space of the page.

    Args:
        line_rows: Line heights, top to bottom.

    Returns:
        The median of the gaps that lie near the most common gap, or None if there are no gaps
        of at least `MINIMUM_LINE_GAP_PIXELS`.
    """
    gaps = [
        lower - upper
        for upper, lower in itertools.pairwise(line_rows)
        if lower - upper >= MINIMUM_LINE_GAP_PIXELS
    ]
    if not gaps:
        return None
    rounded_gaps = Counter(round(gap) for gap in gaps)
    most_common_gap, _ = rounded_gaps.most_common(1)[0]
    similar_gaps = [
        gap for gap in gaps if abs(gap - most_common_gap) <= LINE_GAP_TOLERANCE * most_common_gap
    ]
    return float(np.median(similar_gaps))


def _nearest_row(*, line_rows: list[float], target: float, tolerance: float) -> float | None:
    candidates = [row for row in line_rows if abs(row - target) <= tolerance]
    if not candidates:
        return None
    return min(candidates, key=lambda row: abs(row - target))

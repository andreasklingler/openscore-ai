"""Find the curly braces at the start of a system.

A brace runs down the left of the staves it joins. What tells it from every other stroke there
(the line that opens the system, a square choir bracket) is its tip: near its middle it juts out
to the left, away from the ink right above and right below. A straight stroke has no tip, and a
stroke that bends slowly has none within a few staff spaces.

Which staves a brace joins shows in the gaps between them: beside the opening line, the brace is
one stroke more, so all its gaps have the same number of strokes side by side. A system without
an opening line has the brace alone.
"""

import itertools
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.domain.layout import FIRST_NUMBER, BraceGroup
from app.imaging.page_pixels import InkMask
from app.imaging.staff_geometry import PlacedStaff, line_rows_at, staff_space_between
from app.imaging.staff_lines import LINES_PER_STAFF
from app.imaging.stroke_tracing import strokes_through_window, usual_stroke_count

WINDOW_LEFT_IN_SPACES = 3.0
"""Strokes are looked for from this far left of the staves' left ends: a brace may stand outside
a choir bracket."""

WINDOW_RIGHT_IN_SPACES = 1.5
"""Strokes are looked for up to this far right of the staves' left ends. A staff's left end may
be the brace itself where it stands close to the lines, and the opening line follows."""

GAP_MARGIN_IN_SPACES = 0.25
"""Strokes in a gap are counted this far clear of the staff lines above and below it."""

BRACE_END_MARGIN_IN_SPACES = 1.0
"""A brace may stop this far short of the outer lines of the staves it joins."""

STROKE_BREAK_IN_SPACES = 0.15
"""A stroke may be interrupted for this much of its height, as on a faint scan."""

EDGE_SMOOTHING_HALF_HEIGHT_IN_SPACES = 0.2
"""A stroke's left edge is the median over this many staff spaces above and below, so staff
lines crossing the stroke don't count as part of it."""

TIP_NEIGHBOURHOOD_IN_SPACES = 2.5
"""The tip juts out from the brace's ink within this many staff spaces above and below it."""

MINIMUM_TIP_DEPTH_IN_SPACES = 0.25
"""The tip juts out at least this many staff spaces."""

TIP_ZONE_START = 0.25
"""The tip lies below this share of the brace's height; hand-drawn tips are often off-center."""

TIP_ZONE_END = 0.75
"""The tip lies above this share of the brace's height."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _RowRange:
    """A run of page rows: `first` is included, `end` is not."""

    first: int
    end: int


def find_brace_groups(*, ink: InkMask, placed_staves: Sequence[PlacedStaff]) -> list[BraceGroup]:
    """Find which staves of a system are joined by a curly brace.

    The widest brace wins: the middle staves of a brace around four look like a braced pair.

    Args:
        ink: The page's ink mask.
        placed_staves: The staves of one system, top to bottom.

    Returns:
        The brace groups from top to bottom, not overlapping.
    """
    stroke_counts = [
        _stroke_count_in_gap(ink=ink, upper=upper, lower=lower)
        for upper, lower in itertools.pairwise(placed_staves)
    ]
    brace_groups: list[BraceGroup] = []
    for candidate in _candidate_groups_widest_first(staff_count=len(placed_staves)):
        if any(_overlap(group=group, other_group=candidate) for group in brace_groups):
            continue
        first_index = candidate.first_staff_number - FIRST_NUMBER
        last_index = candidate.last_staff_number - FIRST_NUMBER
        if not _has_same_strokes_in_every_gap(stroke_counts[first_index:last_index]):
            continue
        first_staff = placed_staves[first_index]
        last_staff = placed_staves[last_index]
        if _has_brace(ink=ink, first_staff=first_staff, last_staff=last_staff):
            brace_groups.append(candidate)
    return sorted(brace_groups, key=lambda group: group.first_staff_number)


def _candidate_groups_widest_first(*, staff_count: int) -> list[BraceGroup]:
    """Every run of two or more neighbouring staves, the ones with most staves first."""
    staff_numbers = range(FIRST_NUMBER, FIRST_NUMBER + staff_count)
    candidates = [
        BraceGroup(first_staff_number=first_staff_number, last_staff_number=last_staff_number)
        for first_staff_number, last_staff_number in itertools.combinations(staff_numbers, 2)
    ]
    return sorted(candidates, key=lambda candidate: candidate.staff_count, reverse=True)


def _overlap(*, group: BraceGroup, other_group: BraceGroup) -> bool:
    """Whether two groups share a staff."""
    starts_before_other_ends = group.first_staff_number <= other_group.last_staff_number
    ends_after_other_starts = group.last_staff_number >= other_group.first_staff_number
    return starts_before_other_ends and ends_after_other_starts


def _has_same_strokes_in_every_gap(stroke_counts: Sequence[int]) -> bool:
    """Whether every gap is crossed by the same number of strokes, at least one."""
    return min(stroke_counts) > 0 and min(stroke_counts) == max(stroke_counts)


def _stroke_count_in_gap(*, ink: InkMask, upper: PlacedStaff, lower: PlacedStaff) -> int:
    """How many strokes run through the gap between two staves at their left ends."""
    staff_space = staff_space_between(upper=upper, lower=lower)
    margin = round(GAP_MARGIN_IN_SPACES * staff_space)
    gap_rows = _RowRange(
        first=_line_row_at_left_end(staff=upper, line_index=LINES_PER_STAFF - 1) + margin,
        end=_line_row_at_left_end(staff=lower, line_index=0) - margin,
    )
    if gap_rows.end <= gap_rows.first:
        return 0
    left_ink = _ink_at_left_ends(ink=ink, upper=upper, lower=lower)
    through_strokes = strokes_through_window(
        window_ink=left_ink[gap_rows.first : gap_rows.end],
        maximum_break=round(STROKE_BREAK_IN_SPACES * staff_space),
    )
    return usual_stroke_count(through_strokes)


def _has_brace(*, ink: InkMask, first_staff: PlacedStaff, last_staff: PlacedStaff) -> bool:
    """Whether the leftmost stroke from the first to the last staff has the tip of a brace."""
    staff_space = staff_space_between(upper=first_staff, lower=last_staff)
    margin = round(BRACE_END_MARGIN_IN_SPACES * staff_space)
    first_row = _line_row_at_left_end(staff=first_staff, line_index=0) + margin
    end_row = _line_row_at_left_end(staff=last_staff, line_index=LINES_PER_STAFF - 1) - margin
    left_ink = _ink_at_left_ends(ink=ink, upper=first_staff, lower=last_staff)
    through_strokes = strokes_through_window(
        window_ink=left_ink[first_row:end_row],
        maximum_break=round(STROKE_BREAK_IN_SPACES * staff_space),
    )
    left_edge = _smoothed_left_edge(through_strokes=through_strokes, staff_space=staff_space)
    if left_edge.size == 0:
        return False
    tip_depth = _tip_depth(left_edge=left_edge, staff_space=staff_space)
    return tip_depth >= MINIMUM_TIP_DEPTH_IN_SPACES * staff_space


def _line_row_at_left_end(*, staff: PlacedStaff, line_index: int) -> int:
    """The row of one staff line at the staff's left end."""
    left_column = np.array([staff.extent.left], dtype=np.int64)
    return int(line_rows_at(staff=staff.staff, line_index=line_index, columns=left_column)[0])


def _ink_at_left_ends(*, ink: InkMask, upper: PlacedStaff, lower: PlacedStaff) -> InkMask:
    """The page's columns around the left ends of two staves."""
    staff_space = staff_space_between(upper=upper, lower=lower)
    leftmost_end = min(upper.extent.left, lower.extent.left)
    rightmost_end = max(upper.extent.left, lower.extent.left)
    first_column = max(leftmost_end - round(WINDOW_LEFT_IN_SPACES * staff_space), 0)
    last_column = rightmost_end + round(WINDOW_RIGHT_IN_SPACES * staff_space)
    return ink[:, first_column : last_column + 1]


def _smoothed_left_edge(*, through_strokes: InkMask, staff_space: float) -> NDArray[np.float64]:
    """The column of the leftmost stroke in each row, smoothed; rows in a break are left out.

    Empty when there is no stroke, or less of it than one smoothing window.
    """
    rows_with_ink = np.flatnonzero(through_strokes.any(axis=1))
    leftmost_columns = through_strokes[rows_with_ink].argmax(axis=1)
    smoothing_height = 2 * round(EDGE_SMOOTHING_HALF_HEIGHT_IN_SPACES * staff_space) + 1
    if leftmost_columns.size < smoothing_height:
        return np.zeros(0, dtype=np.float64)
    smoothing_windows = np.lib.stride_tricks.sliding_window_view(leftmost_columns, smoothing_height)
    return np.median(smoothing_windows, axis=1)


def _tip_depth(*, left_edge: NDArray[np.float64], staff_space: float) -> float:
    """How far the edge juts out to the left, in pixels, at its sharpest point near the middle.

    Measured against the ink above and the ink below; the smaller distance counts, so a leaning
    stroke or one that ends sideways has no depth.
    """
    neighbourhood = round(TIP_NEIGHBOURHOOD_IN_SPACES * staff_space)
    first_tip_row = int(TIP_ZONE_START * left_edge.size)
    last_tip_row = int(TIP_ZONE_END * left_edge.size)
    depths: list[float] = []
    for row in range(first_tip_row, last_tip_row + 1):
        edge_above = left_edge[max(row - neighbourhood, 0) : row + 1]
        edge_below = left_edge[row : row + neighbourhood + 1]
        nearer_side = min(float(edge_above.max()), float(edge_below.max()))
        depths.append(nearer_side - float(left_edge[row]))
    return max(depths)

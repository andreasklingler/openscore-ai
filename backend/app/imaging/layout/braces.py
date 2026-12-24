"""Find the curly braces at the start of a system.

A brace runs down the left of the staves it joins. Its shape tells it from every other stroke
there (the line that opens the system, a square choir bracket). Seen from the middle outwards:

- the tip: one sharp point that juts out to the left, away from the ink right above and below;
- on each side of it the arm, which swings right first and then bends back to the left.

A straight line with a mark touching it has no such arms, and a shaky line has several tips.

Which staves a brace joins shows in the gaps between them: beside the opening line, the brace is
one stroke more, so all its gaps have the same number of strokes side by side. A system without
an opening line has the brace alone.
"""

import itertools
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.domain.sheet.layout import (
    FIRST_NUMBER,
    BraceGroup,
)
from app.imaging.pixels.page_pixels import (
    InkMask,
)
from app.imaging.pixels.staff_geometry import (
    PlacedStaff,
    line_rows_at,
    staff_space_between,
)
from app.imaging.pixels.staff_lines import (
    LINES_PER_STAFF,
)
from app.imaging.pixels.stroke_tracing import (
    left_edge_of_stroke,
    strokes_through_window,
    usual_stroke_count,
)

MAXIMUM_BRACED_STAVES = 4
"""A brace joins at most this many staves; keyboard parts have two or three."""

WINDOW_LEFT_IN_SPACES = 3.0
"""Strokes are looked for from this far left of the staves' left ends: a brace may stand outside
a choir bracket."""

WINDOW_RIGHT_IN_SPACES = 1.5
"""Strokes are looked for up to this far right of the staves' left ends. A staff's left end may
be the brace itself where it stands close to the lines, and the opening line follows."""

GAP_MARGIN_IN_SPACES = 0.25
"""Strokes in a gap are counted this far clear of the staff lines above and below it."""

BRACE_END_MARGIN_IN_SPACES = 2.0
"""A brace may stop this far short of the outer lines of the staves it joins."""

STROKE_BREAK_IN_SPACES = 0.15
"""A stroke may be interrupted for this much of its height, as on a faint scan."""

EDGE_SMOOTHING_HALF_HEIGHT_IN_SPACES = 0.2
"""A stroke's left edge is the median over this many staff spaces above and below, so staff
lines crossing the stroke don't count as part of it."""

MINIMUM_TIP_DEPTH_IN_SPACES = 0.25
"""The tip juts out at least this many staff spaces."""

TIP_HALF_HEIGHT_IN_SPACES = 1.0
"""How far the tip juts out is measured against the ink up to this far above and below it. A tip
is sharp, so it reaches its depth within this height; a slow bend does not."""

SHOULDER_DISTANCE_IN_SPACES = 2.5
"""Each arm is furthest right within this many staff spaces of the tip."""

MINIMUM_ARM_BEND_IN_SPACES = 0.08
"""Beyond that point each arm bends back to the left by at least this many staff spaces."""

MINIMUM_BEND_OF_BOTH_ARMS_IN_SPACES = 0.3
"""Together the arms bend back by at least this much. In a hand-drawn brace one arm may be nearly
straight, but a shaky line with a mark touching it bends only a little on both sides."""

SECOND_TIP_DEPTH_SHARE = 0.5
"""A stroke with another point jutting out more than this share of the tip's depth is shaky, not
a brace."""

TIP_ZONE_START = 0.25
"""The tip lies below this share of the brace's height; hand-drawn tips are often off-center."""

TIP_ZONE_END = 0.75
"""The tip lies above this share of the brace's height."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _LeftEnds:
    """The rows looked at around the left ends of two staves.

    Attributes:
        upper: The upper staff.
        lower: The lower staff.
        first_row: The first page row looked at.
        end_row: The page row after the last one looked at.
    """

    upper: PlacedStaff
    lower: PlacedStaff
    first_row: int
    end_row: int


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
    """Every run of 2 to `MAXIMUM_BRACED_STAVES` staves, the ones with most staves first."""
    staff_numbers = range(FIRST_NUMBER, FIRST_NUMBER + staff_count)
    candidates = [
        BraceGroup(first_staff_number=first_staff_number, last_staff_number=last_staff_number)
        for first_staff_number, last_staff_number in itertools.combinations(staff_numbers, 2)
    ]
    small_candidates = [
        candidate for candidate in candidates if candidate.staff_count <= MAXIMUM_BRACED_STAVES
    ]
    return sorted(small_candidates, key=lambda candidate: candidate.staff_count, reverse=True)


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
    margin = round(GAP_MARGIN_IN_SPACES * staff_space_between(upper=upper, lower=lower))
    gap = _LeftEnds(
        upper=upper,
        lower=lower,
        first_row=_line_row_at_left_end(staff=upper, line_index=LINES_PER_STAFF - 1) + margin,
        end_row=_line_row_at_left_end(staff=lower, line_index=0) - margin,
    )
    if gap.end_row <= gap.first_row:
        return 0
    return usual_stroke_count(_strokes_through(ink=ink, left_ends=gap))


def _has_brace(*, ink: InkMask, first_staff: PlacedStaff, last_staff: PlacedStaff) -> bool:
    """Whether one of the strokes from the first to the last staff has the shape of a brace."""
    staff_space = staff_space_between(upper=first_staff, lower=last_staff)
    margin = round(BRACE_END_MARGIN_IN_SPACES * staff_space)
    braced_staves = _LeftEnds(
        upper=first_staff,
        lower=last_staff,
        first_row=_line_row_at_left_end(staff=first_staff, line_index=0) + margin,
        end_row=_line_row_at_left_end(staff=last_staff, line_index=LINES_PER_STAFF - 1) - margin,
    )
    through_strokes = _strokes_through(ink=ink, left_ends=braced_staves)
    left_edges = [
        left_edge_of_stroke(through_strokes=through_strokes, stroke_index=stroke_index)
        for stroke_index in range(usual_stroke_count(through_strokes))
    ]
    return any(
        _has_brace_shape(left_edge=left_edge, staff_space=staff_space) for left_edge in left_edges
    )


def _strokes_through(*, ink: InkMask, left_ends: _LeftEnds) -> InkMask:
    """The strokes that run through all the rows, in the columns around the staves' left ends."""
    upper = left_ends.upper
    lower = left_ends.lower
    staff_space = staff_space_between(upper=upper, lower=lower)
    leftmost_end = min(upper.extent.left, lower.extent.left)
    rightmost_end = max(upper.extent.left, lower.extent.left)
    first_column = max(leftmost_end - round(WINDOW_LEFT_IN_SPACES * staff_space), 0)
    last_column = rightmost_end + round(WINDOW_RIGHT_IN_SPACES * staff_space)
    return strokes_through_window(
        window_ink=ink[left_ends.first_row : left_ends.end_row, first_column : last_column + 1],
        maximum_break=round(STROKE_BREAK_IN_SPACES * staff_space),
    )


def _line_row_at_left_end(*, staff: PlacedStaff, line_index: int) -> int:
    """The row of one staff line at the staff's left end."""
    left_column = np.array([staff.extent.left], dtype=np.int64)
    return int(line_rows_at(staff=staff.staff, line_index=line_index, columns=left_column)[0])


def _has_brace_shape(*, left_edge: NDArray[np.float64], staff_space: float) -> bool:
    """Whether a stroke has one sharp tip near its middle and two arms that bend back."""
    upright_edge = _upright(_smoothed(left_edge=left_edge, staff_space=staff_space))
    tip_depths = _tip_depth_per_row(left_edge=upright_edge, staff_space=staff_space)
    first_tip_row = int(TIP_ZONE_START * upright_edge.size)
    last_tip_row = int(TIP_ZONE_END * upright_edge.size)
    tip_row = first_tip_row + int(np.argmax(tip_depths[first_tip_row : last_tip_row + 1]))
    tip_depth = float(tip_depths[tip_row])
    if tip_depth < MINIMUM_TIP_DEPTH_IN_SPACES * staff_space:
        return False
    if _has_second_tip(tip_depths=tip_depths, tip_row=tip_row, staff_space=staff_space):
        return False
    return _arms_bend_back(edge=upright_edge, tip_row=tip_row, staff_space=staff_space)


def _has_second_tip(*, tip_depths: NDArray[np.float64], tip_row: int, staff_space: float) -> bool:
    """Whether another point, clear of the tip, juts out nearly as far: the line is shaky."""
    shoulder_distance = round(SHOULDER_DISTANCE_IN_SPACES * staff_space)
    depths_above_tip = tip_depths[: max(tip_row - shoulder_distance, 0)]
    depths_below_tip = tip_depths[tip_row + shoulder_distance + 1 :]
    other_depths = np.concatenate([depths_above_tip, depths_below_tip])
    return bool(np.any(other_depths > SECOND_TIP_DEPTH_SHARE * tip_depths[tip_row]))


def _arms_bend_back(*, edge: NDArray[np.float64], tip_row: int, staff_space: float) -> bool:
    """Whether the edge swings right and then back left, both above and below the tip."""
    bend_above = _arm_bend(arm=edge[: tip_row + 1][::-1], staff_space=staff_space)
    bend_below = _arm_bend(arm=edge[tip_row:], staff_space=staff_space)
    smaller_bend = min(bend_above, bend_below)
    bend_of_both_arms = bend_above + bend_below
    return (
        smaller_bend >= MINIMUM_ARM_BEND_IN_SPACES * staff_space
        and bend_of_both_arms >= MINIMUM_BEND_OF_BOTH_ARMS_IN_SPACES * staff_space
    )


def _smoothed(*, left_edge: NDArray[np.float64], staff_space: float) -> NDArray[np.float64]:
    """The edge with each row replaced by the median of the rows around it."""
    half_height = round(EDGE_SMOOTHING_HALF_HEIGHT_IN_SPACES * staff_space)
    padded_edge = np.pad(left_edge, half_height, mode="edge")
    windows = np.lib.stride_tricks.sliding_window_view(padded_edge, 2 * half_height + 1)
    return np.median(windows, axis=1)


def _upright(left_edge: NDArray[np.float64]) -> NDArray[np.float64]:
    """The edge with the stroke's lean taken out, so both arms of a leaning brace look alike.

    The lean is measured between the medians of the top and bottom third, which a mark touching
    the stroke does not move.
    """
    top_third, _, bottom_third = np.array_split(left_edge, 3)
    third_distance = 2 * left_edge.size / 3
    lean_per_row = float(np.median(bottom_third) - np.median(top_third)) / third_distance
    rows = np.arange(left_edge.size, dtype=np.float64)
    return left_edge - lean_per_row * rows


def _tip_depth_per_row(
    *, left_edge: NDArray[np.float64], staff_space: float
) -> NDArray[np.float64]:
    """For each row, how far the edge juts out to the left there, in pixels.

    Measured against the ink just above and just below; the smaller distance counts, so a
    leaning stroke or one that ends sideways has no depth.
    """
    half_height = round(TIP_HALF_HEIGHT_IN_SPACES * staff_space)
    padded_edge = np.pad(left_edge, half_height, mode="edge")
    windows = np.lib.stride_tricks.sliding_window_view(padded_edge, half_height + 1)
    furthest_right = windows.max(axis=1)
    furthest_right_above = furthest_right[: left_edge.size]
    furthest_right_below = furthest_right[half_height:]
    return np.minimum(furthest_right_above, furthest_right_below) - left_edge


def _arm_bend(*, arm: NDArray[np.float64], staff_space: float) -> float:
    """How far an arm, followed from the tip to its end, bends back to the left, in pixels."""
    shoulder_distance = round(SHOULDER_DISTANCE_IN_SPACES * staff_space)
    shoulder_row = int(np.argmax(arm[: shoulder_distance + 1]))
    return float(arm[shoulder_row] - arm[shoulder_row:].min())

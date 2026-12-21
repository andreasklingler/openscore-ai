"""Group the staves of a page into systems.

Two neighbouring staves belong to one system when a stroke joins them: a bar line, or the line
at the start of a system, drawn through the gap between them. Choir staves are often not joined,
so the gap counts too: systems lie further apart than the staves inside a system. On a page whose
gaps are all about the same and where no stroke joins two staves (a single melody line), each
staff is a system of its own.
"""

import itertools
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.domain.layout import FIRST_NUMBER, PageLayout, StaffLayout, SystemLayout
from app.domain.score.provenance import BoundingBox
from app.imaging.page_analysis import PageSize
from app.imaging.page_pixels import InkMask
from app.imaging.staff_lines import LINES_PER_STAFF, Staff

MINIMUM_INKED_LINES = 4
"""A column belongs to a staff where at least this many of its five lines have ink."""

LINE_BREAK_IN_SPACES = 2
"""Staff lines may be interrupted for less than this many staff spaces and still be one staff."""

JOINING_STROKE_INK_SHARE = 0.9
"""A column joins two staves where at least this share of the gap between them is ink."""

JOINING_STROKE_MARGIN_IN_SPACES = 1
"""A joining stroke may lie this far left or right of the columns both staves cover."""

JOINING_STROKE_HALF_WIDTH_IN_SPACES = 0.25
"""A leaning stroke may drift this far left or right while crossing the gap."""

MINIMUM_SAMPLES_FOR_SLOPE = 2
"""Beyond its samples a staff keeps the slant of its samples; one sample gives no slant."""

SYSTEM_GAP_RATIO = 1.5
"""A gap this many times the usual gap, and the narrow gaps, separates two systems."""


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


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffGap:
    """What the image shows between two neighbouring staves.

    Attributes:
        height_in_spaces: From the upper staff's bottom line to the lower staff's top line, in
            staff spaces.
        is_joined_by_stroke: Whether a vertical stroke runs through the whole gap.
    """

    height_in_spaces: float
    is_joined_by_stroke: bool


def page_layout_from_staves(*, ink: InkMask, staves: Sequence[Staff]) -> PageLayout:
    """Group the staves of a page into systems.

    Args:
        ink: The page's ink mask.
        staves: The page's staves from `find_staves`, top to bottom.

    Returns:
        The page's systems, top to bottom; no systems if there are no staves.
    """
    placed_staves = [
        PlacedStaff(staff=staff, extent=staff_extent(ink=ink, staff=staff)) for staff in staves
    ]
    gaps = [
        staff_gap(ink=ink, upper=upper, lower=lower)
        for upper, lower in itertools.pairwise(placed_staves)
    ]
    new_system_flags = new_system_flags_from_gaps(gaps)
    staves_per_system = _split_into_systems(
        placed_staves=placed_staves, new_system_flags=new_system_flags
    )
    page_height, page_width = ink.shape
    page_size = PageSize(width=page_width, height=page_height)
    systems = tuple(
        _system_layout(
            system_number=system_index + FIRST_NUMBER,
            placed_staves=system_staves,
            page_size=page_size,
        )
        for system_index, system_staves in enumerate(staves_per_system)
    )
    return PageLayout(systems=systems)


def new_system_flags_from_gaps(gaps: Sequence[StaffGap]) -> tuple[bool, ...]:
    """Decide for each gap between neighbouring staves whether the lower staff starts a system.

    A joining stroke always keeps two staves together. The gaps split systems only where they
    clearly fall into two sizes: wide gaps at least `SYSTEM_GAP_RATIO` times the usual (median)
    gap, and at least that ratio wider than every narrow one, and the split gives every system
    the same staff count. Otherwise the strokes decide alone: unjoined staves start a new system,
    so a page with no strokes has one staff per system.

    Args:
        gaps: The gaps between neighbouring staves, top to bottom.

    Returns:
        One flag per gap: True where the staff below the gap starts a new system.
    """
    flags_by_strokes = tuple(not gap.is_joined_by_stroke for gap in gaps)
    wide_gap_flags = _wide_gap_flags(gaps)
    if wide_gap_flags is None:
        return flags_by_strokes
    flags_by_gaps = tuple(
        is_wide and not gap.is_joined_by_stroke
        for gap, is_wide in zip(gaps, wide_gap_flags, strict=True)
    )
    if not _gives_equal_staff_counts(flags_by_gaps):
        return flags_by_strokes
    return flags_by_gaps


def _wide_gap_flags(gaps: Sequence[StaffGap]) -> tuple[bool, ...] | None:
    """Which gaps are wide, or None when the gaps don't clearly fall into two sizes.

    Gaps of zero or less (staves found overlapping) count as narrow and don't set the usual gap.
    """
    positive_heights = [gap.height_in_spaces for gap in gaps if gap.height_in_spaces > 0]
    if not positive_heights:
        return None
    usual_height = float(np.median(positive_heights))
    wide_flags = tuple(gap.height_in_spaces >= SYSTEM_GAP_RATIO * usual_height for gap in gaps)
    wide_heights = [
        gap.height_in_spaces for gap, is_wide in zip(gaps, wide_flags, strict=True) if is_wide
    ]
    narrow_heights = [
        gap.height_in_spaces for gap, is_wide in zip(gaps, wide_flags, strict=True) if not is_wide
    ]
    if not wide_heights:
        return None
    if min(wide_heights) < SYSTEM_GAP_RATIO * max(narrow_heights):
        return None
    return wide_flags


def _gives_equal_staff_counts(new_system_flags: Sequence[bool]) -> bool:
    """Whether splitting at these flags gives every system the same number of staves."""
    staff_counts = [1]
    for is_new_system in new_system_flags:
        if is_new_system:
            staff_counts.append(1)
        else:
            staff_counts[-1] += 1
    return len(set(staff_counts)) == 1


def staff_extent(*, ink: InkMask, staff: Staff) -> StaffExtent:
    """Find the columns a staff's lines cover.

    Labels, clefs and notes near the staff cover a few line heights at most, so a column counts
    where at least `MINIMUM_INKED_LINES` lines have ink. The longest run of such columns, with
    breaks shorter than `LINE_BREAK_IN_SPACES`, is the staff.

    Args:
        ink: The page's ink mask.
        staff: A staff found on the page.

    Returns:
        The staff's columns; the strips it was found in if no column shows its lines.
    """
    page_width = ink.shape[1]
    columns = np.arange(page_width, dtype=np.int64)
    inked_line_counts = np.zeros(page_width, dtype=np.int64)
    for line_index in range(LINES_PER_STAFF):
        line_rows = _line_rows_at(staff=staff, line_index=line_index, columns=columns)
        inked_line_counts += _has_ink_near_rows(ink=ink, rows=line_rows, columns=columns)
    staff_columns = np.flatnonzero(inked_line_counts >= MINIMUM_INKED_LINES)
    if staff_columns.size == 0:
        return StaffExtent(left=round(min(staff.sample_xs)), right=round(max(staff.sample_xs)))
    longest_run = _longest_run(
        columns=staff_columns, maximum_break=LINE_BREAK_IN_SPACES * _line_gap(staff)
    )
    return StaffExtent(left=int(longest_run[0]), right=int(longest_run[-1]))


def staff_gap(*, ink: InkMask, upper: PlacedStaff, lower: PlacedStaff) -> StaffGap:
    """Measure the gap between two neighbouring staves and look for a stroke joining them.

    Args:
        ink: The page's ink mask.
        upper: The upper staff.
        lower: The staff right below it.

    Returns:
        The gap's height, measured in the middle of the columns both staves cover, and whether
        a stroke joins the staves.
    """
    common_left = max(upper.extent.left, lower.extent.left)
    common_right = min(upper.extent.right, lower.extent.right)
    middle_x = np.array([(common_left + common_right) / 2], dtype=np.float64)
    upper_bottom_y = _line_ys_at(staff=upper.staff, line_index=LINES_PER_STAFF - 1, xs=middle_x)
    lower_top_y = _line_ys_at(staff=lower.staff, line_index=0, xs=middle_x)
    gap_height = float(lower_top_y[0] - upper_bottom_y[0])
    return StaffGap(
        height_in_spaces=gap_height / _staff_space_between(upper=upper, lower=lower),
        is_joined_by_stroke=_has_joining_stroke(ink=ink, upper=upper, lower=lower),
    )


def _has_joining_stroke(*, ink: InkMask, upper: PlacedStaff, lower: PlacedStaff) -> bool:
    """Whether a stroke covers `JOINING_STROKE_INK_SHARE` of the gap between two staves.

    Hand-drawn strokes lean, so each column also takes the ink of its neighbours up to
    `JOINING_STROKE_HALF_WIDTH_IN_SPACES` left and right.
    """
    staff_space = _staff_space_between(upper=upper, lower=lower)
    columns = _stroke_search_columns(page_width=ink.shape[1], upper=upper, lower=lower)
    gap_tops = _line_rows_at(staff=upper.staff, line_index=LINES_PER_STAFF - 1, columns=columns)
    gap_bottoms = _line_rows_at(staff=lower.staff, line_index=0, columns=columns)
    if columns.size == 0 or np.any(gap_bottoms <= gap_tops):
        return False
    last_page_row = ink.shape[0] - 1
    first_row = max(int(gap_tops.min()), 0)
    last_row = min(int(gap_bottoms.max()), last_page_row)
    rows = np.arange(first_row, last_row + 1, dtype=np.int64)
    leaning_ink = _ink_with_neighbour_columns(
        ink=ink[rows[0] : rows[-1] + 1],
        columns=columns,
        half_width=round(JOINING_STROKE_HALF_WIDTH_IN_SPACES * staff_space),
    )
    is_in_gap = (rows[:, np.newaxis] >= gap_tops) & (rows[:, np.newaxis] <= gap_bottoms)
    ink_in_gap = (leaning_ink & is_in_gap).sum(axis=0)
    gap_heights = gap_bottoms - gap_tops + 1
    return bool(np.any(ink_in_gap >= JOINING_STROKE_INK_SHARE * gap_heights))


def _stroke_search_columns(
    *, page_width: int, upper: PlacedStaff, lower: PlacedStaff
) -> NDArray[np.int64]:
    """The columns both staves cover, widened by `JOINING_STROKE_MARGIN_IN_SPACES`."""
    staff_space = _staff_space_between(upper=upper, lower=lower)
    margin = round(JOINING_STROKE_MARGIN_IN_SPACES * staff_space)
    first_column = max(max(upper.extent.left, lower.extent.left) - margin, 0)
    last_column = min(min(upper.extent.right, lower.extent.right) + margin, page_width - 1)
    return np.arange(first_column, last_column + 1, dtype=np.int64)


def _ink_with_neighbour_columns(
    *, ink: InkMask, columns: NDArray[np.int64], half_width: int
) -> InkMask:
    """For each of the columns, whether it or a column up to `half_width` away has ink."""
    last_column = ink.shape[1] - 1
    widened_ink = np.zeros((ink.shape[0], columns.size), dtype=np.bool_)
    for column_offset in range(-half_width, half_width + 1):
        shifted_columns = np.clip(columns + column_offset, 0, last_column)
        widened_ink |= ink[:, shifted_columns]
    return widened_ink


def _line_ys_at(*, staff: Staff, line_index: int, xs: NDArray[np.float64]) -> NDArray[np.float64]:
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


def _line_rows_at(
    *, staff: Staff, line_index: int, columns: NDArray[np.int64]
) -> NDArray[np.int64]:
    """The row of one staff line at each column."""
    line_ys = _line_ys_at(staff=staff, line_index=line_index, xs=columns.astype(np.float64))
    return np.rint(line_ys).astype(np.int64)


def _has_ink_near_rows(
    *, ink: InkMask, rows: NDArray[np.int64], columns: NDArray[np.int64]
) -> NDArray[np.bool_]:
    """Whether each column has ink at its row or one row above or below (line thickness)."""
    last_row = ink.shape[0] - 1
    has_ink = np.zeros(columns.size, dtype=np.bool_)
    for row_offset in (-1, 0, 1):
        shifted_rows = np.clip(rows + row_offset, 0, last_row)
        has_ink |= ink[shifted_rows, columns]
    return has_ink


def _longest_run(*, columns: NDArray[np.int64], maximum_break: float) -> NDArray[np.int64]:
    """The longest group of sorted columns with no break wider than `maximum_break`."""
    break_indexes = np.flatnonzero(np.diff(columns) - 1 >= maximum_break) + 1
    runs = np.split(columns, break_indexes)
    return max(runs, key=lambda run: int(run[-1] - run[0]))


def _staff_space_between(*, upper: PlacedStaff, lower: PlacedStaff) -> float:
    """The mean staff space of two staves, in pixels."""
    return (_line_gap(upper.staff) + _line_gap(lower.staff)) / 2


def _line_gap(staff: Staff) -> float:
    """The staff's usual distance between two neighbouring lines, in pixels."""
    return float(np.median([staff.line_gap_at(x) for x in staff.sample_xs]))


def _split_into_systems(
    *, placed_staves: Sequence[PlacedStaff], new_system_flags: Sequence[bool]
) -> list[list[PlacedStaff]]:
    if not placed_staves:
        return []
    systems: list[list[PlacedStaff]] = []
    is_new_system_per_staff = [True, *new_system_flags]
    for placed_staff, is_new_system in zip(placed_staves, is_new_system_per_staff, strict=True):
        if is_new_system:
            systems.append([])
        systems[-1].append(placed_staff)
    return systems


def _system_layout(
    *, system_number: int, placed_staves: Sequence[PlacedStaff], page_size: PageSize
) -> SystemLayout:
    staff_layouts = tuple(
        StaffLayout(
            staff_number=staff_index + FIRST_NUMBER,
            box=_staff_box(placed_staff=placed_staff, page_size=page_size),
        )
        for staff_index, placed_staff in enumerate(placed_staves)
    )
    return SystemLayout(system_number=system_number, staves=staff_layouts)


def _staff_box(*, placed_staff: PlacedStaff, page_size: PageSize) -> BoundingBox:
    """The box from the staff's left to its right end and from its top to its bottom line.

    Slanted staves get the box around both ends.
    """
    staff = placed_staff.staff
    extent = placed_staff.extent
    end_xs = np.array([extent.left, extent.right], dtype=np.float64)
    top_line_ys = _line_ys_at(staff=staff, line_index=0, xs=end_xs)
    bottom_line_ys = _line_ys_at(staff=staff, line_index=LINES_PER_STAFF - 1, xs=end_xs)
    top_row = float(top_line_ys.min())
    bottom_row = float(bottom_line_ys.max())
    return BoundingBox(
        x0=_fraction_of(pixels=extent.left, total=page_size.width),
        y0=_fraction_of(pixels=top_row, total=page_size.height),
        x1=_fraction_of(pixels=extent.right + 1, total=page_size.width),
        y1=_fraction_of(pixels=bottom_row + 1, total=page_size.height),
    )


def _fraction_of(*, pixels: float, total: int) -> float:
    """A pixel position as a share of the page, kept on the page."""
    return min(max(pixels / total, 0.0), 1.0)

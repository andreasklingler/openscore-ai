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
"""Staff lines may be interrupted for up to this many staff spaces and still be one staff."""

JOINING_STROKE_INK_SHARE = 0.9
"""A column joins two staves where at least this share of the gap between them is ink."""

JOINING_STROKE_MARGIN_IN_SPACES = 1
"""A joining stroke may lie this far left or right of the columns both staves cover."""

SYSTEM_GAP_RATIO = 1.5
"""A gap at least this many times the narrowest gap on the page separates two systems."""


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
    new_system_flags = starts_new_system(gaps)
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


def starts_new_system(gaps: Sequence[StaffGap]) -> tuple[bool, ...]:
    """Decide for each gap between neighbouring staves whether the lower staff starts a system.

    A joining stroke always keeps two staves together. Otherwise, where the gaps differ, a gap
    at least `SYSTEM_GAP_RATIO` times the narrowest one separates systems. Where all gaps are
    about the same, the strokes decide: if some staves are joined, the others are not in one
    system; if none are, every staff is its own system.

    Args:
        gaps: The gaps between neighbouring staves, top to bottom.

    Returns:
        One flag per gap: True where the staff below the gap starts a new system.
    """
    if not gaps:
        return ()
    narrowest_gap = min(gap.height_in_spaces for gap in gaps)
    system_gap_minimum = SYSTEM_GAP_RATIO * narrowest_gap
    is_wide_by_gap = [gap.height_in_spaces >= system_gap_minimum for gap in gaps]
    if any(is_wide_by_gap):
        return tuple(
            is_wide and not gap.is_joined_by_stroke
            for gap, is_wide in zip(gaps, is_wide_by_gap, strict=True)
        )
    return tuple(not gap.is_joined_by_stroke for gap in gaps)


def staff_extent(*, ink: InkMask, staff: Staff) -> StaffExtent:
    """Find the columns a staff's lines cover.

    Labels, clefs and notes near the staff cover a few line heights at most, so a column counts
    where at least `MINIMUM_INKED_LINES` lines have ink. The longest run of such columns, with
    breaks up to `LINE_BREAK_IN_SPACES`, is the staff.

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
    """
    common_left = max(upper.extent.left, lower.extent.left)
    common_right = min(upper.extent.right, lower.extent.right)
    middle_x = (common_left + common_right) / 2
    gap_height = lower.staff.line_ys_at(middle_x)[0] - upper.staff.bottom_line_y_at(middle_x)
    staff_space = (_line_gap(upper.staff) + _line_gap(lower.staff)) / 2
    margin = round(JOINING_STROKE_MARGIN_IN_SPACES * staff_space)
    page_width = ink.shape[1]
    first_column = max(common_left - margin, 0)
    last_column = min(common_right + margin, page_width - 1)
    columns = np.arange(first_column, last_column + 1, dtype=np.int64)
    return StaffGap(
        height_in_spaces=gap_height / staff_space,
        is_joined_by_stroke=_has_joining_stroke(
            ink=ink, placed_staves=(upper, lower), columns=columns
        ),
    )


def _has_joining_stroke(
    *, ink: InkMask, placed_staves: tuple[PlacedStaff, PlacedStaff], columns: NDArray[np.int64]
) -> bool:
    """Whether a column holds ink over `JOINING_STROKE_INK_SHARE` of the gap between staves.

    Counts the ink of every column at once with a running sum over the rows of the gap.
    """
    upper, lower = placed_staves
    gap_tops = _line_rows_at(staff=upper.staff, line_index=LINES_PER_STAFF - 1, columns=columns)
    gap_bottoms = _line_rows_at(staff=lower.staff, line_index=0, columns=columns)
    if columns.size == 0 or np.any(gap_bottoms <= gap_tops):
        return False
    first_row = int(gap_tops.min())
    gap_ink = ink[first_row : int(gap_bottoms.max()) + 1, columns]
    ink_above_row = np.vstack([np.zeros((1, columns.size), dtype=np.int64), gap_ink.cumsum(axis=0)])
    column_indexes = np.arange(columns.size)
    ink_in_gap = (
        ink_above_row[gap_bottoms - first_row + 1, column_indexes]
        - ink_above_row[gap_tops - first_row, column_indexes]
    )
    gap_heights = gap_bottoms - gap_tops + 1
    return bool(np.any(ink_in_gap >= JOINING_STROKE_INK_SHARE * gap_heights))


def _line_rows_at(
    *, staff: Staff, line_index: int, columns: NDArray[np.int64]
) -> NDArray[np.int64]:
    """The row of one staff line at each column, read between the staff's samples."""
    sample_line_ys = [line_ys[line_index] for line_ys in staff.line_ys]
    line_ys = np.interp(columns, staff.sample_xs, sample_line_ys)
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
    break_indexes = np.flatnonzero(np.diff(columns) > maximum_break) + 1
    runs = np.split(columns, break_indexes)
    return max(runs, key=lambda run: int(run[-1] - run[0]))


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
    end_line_ys = [staff.line_ys_at(extent.left), staff.line_ys_at(extent.right)]
    top_row = min(line_ys[0] for line_ys in end_line_ys)
    bottom_row = max(line_ys[-1] for line_ys in end_line_ys)
    return BoundingBox(
        x0=_fraction_of(pixels=extent.left, total=page_size.width),
        y0=_fraction_of(pixels=top_row, total=page_size.height),
        x1=_fraction_of(pixels=extent.right + 1, total=page_size.width),
        y1=_fraction_of(pixels=bottom_row + 1, total=page_size.height),
    )


def _fraction_of(*, pixels: float, total: int) -> float:
    """A pixel position as a share of the page, kept on the page."""
    return min(max(pixels / total, 0.0), 1.0)

"""Find the bar lines of a staff.

A bar line is a vertical stroke from a staff's top line to its bottom line. Three things tell it
from other strokes of that height:

- it stops at the staff, or runs on through the gap to a neighbouring staff of its system
  (a stem of a note far above or below the staff reaches further out);
- no note head sits on it (a long stem through the whole staff carries one);
- two strokes close together are one double bar line.

A stroke at the staff's left end opens the system and ends no measure, so it is left out. The
last bar line closes the staff when no music follows it.
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.imaging.pixels.page_pixels import InkMask
from app.imaging.pixels.staff_geometry import (
    ColumnRange,
    PlacedStaff,
    ink_with_neighbour_columns,
    line_gap,
    line_rows_at,
)
from app.imaging.pixels.staff_ink import (
    StaffInk,
    has_music_between_lines,
    has_note_head_on_stroke,
    staff_ink_of,
)
from app.imaging.pixels.staff_lines import LINES_PER_STAFF

STAFF_INK_SHARE = 0.9
"""A column is part of a bar line where at least this share of the staff's height is ink."""

GAP_INK_SHARE = 0.9
"""A bar line runs on to the next staff where it covers at least this share of the gap."""

LEAN_HALF_WIDTH_IN_SPACES = 0.25
"""A leaning stroke may drift this far left or right while crossing the staff."""

OVERHANG_NEAREST_IN_SPACES = 1.0
"""The band looked at for a stroke reaching out of the staff starts this far beyond the top or
bottom line."""

OVERHANG_FURTHEST_IN_SPACES = 2.0
"""The band looked at for a stroke reaching out of the staff ends this far beyond the line."""

OVERHANG_INK_SHARE = 0.5
"""A stroke reaches out of the staff where at least this share of the band beyond it is ink."""

DOUBLE_BAR_LINE_GAP_IN_SPACES = 1.0
"""Strokes at most this far apart are one bar line (a double or final bar line)."""

OPENING_LINE_MARGIN_IN_SPACES = 1.0
"""A stroke starting this close to the staff's left end opens the system."""

BAR_LINE_MARGIN_IN_SPACES = 0.5
"""Music after the last bar line is looked for from this far right of it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffInSystem:
    """A staff with its neighbours in the same system, which its bar lines may run on to.

    Attributes:
        staff: The staff whose bar lines are looked for.
        staff_above: The staff above it in its system; None for the top staff.
        staff_below: The staff below it in its system; None for the bottom staff.
    """

    staff: PlacedStaff
    staff_above: PlacedStaff | None
    staff_below: PlacedStaff | None


@dataclass(frozen=True, slots=True, kw_only=True)
class FoundBarLine:
    """A bar line in pixels.

    Attributes:
        left: The stroke's leftmost column.
        right: The stroke's rightmost column, included.
        is_joined_to_staff_below: Whether it runs on through the gap to the staff below.
    """

    left: int
    right: int
    is_joined_to_staff_below: bool

    @property
    def columns(self) -> ColumnRange:
        """The stroke's columns."""
        return ColumnRange(left=self.left, right=self.right)


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffBarLines:
    """The bar lines of one staff.

    Attributes:
        bar_lines: The bar lines that end a measure, left to right; the line opening the system
            is not one of them.
        ends_with_bar_line: Whether the last bar line closes the staff: no music follows it.
    """

    bar_lines: tuple[FoundBarLine, ...]
    ends_with_bar_line: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class _RowBand:
    """For each column, the first and last row of a band, both included."""

    tops: NDArray[np.int64]
    bottoms: NDArray[np.int64]


@dataclass(frozen=True, slots=True, kw_only=True)
class _BandsAroundStaff:
    """The row bands looked at for each column of a staff.

    Attributes:
        staff: From the top line to the bottom line.
        beyond_top: The band above the top line where a stem reaching out of the staff has ink.
        beyond_bottom: The same band below the bottom line.
        gap_above: The gap to the staff above in the system; None for the top staff.
        gap_below: The gap to the staff below in the system; None for the bottom staff.
    """

    staff: _RowBand
    beyond_top: _RowBand
    beyond_bottom: _RowBand
    gap_above: _RowBand | None
    gap_below: _RowBand | None

    def all_bands(self) -> list[_RowBand]:
        """Every band that is set."""
        bands = [self.staff, self.beyond_top, self.beyond_bottom, self.gap_above, self.gap_below]
        return [band for band in bands if band is not None]


@dataclass(frozen=True, slots=True, kw_only=True)
class _ColumnScan:
    """The columns searched for bar lines and how far a leaning stroke may drift.

    Attributes:
        columns: The page columns, left to right.
        lean_half_width: How many columns left and right each column takes ink from.
    """

    columns: NDArray[np.int64]
    lean_half_width: int


@dataclass(frozen=True, slots=True, kw_only=True)
class _LeaningInk:
    """The ink around a staff, each column taking the ink of its neighbours.

    Neighbours up to `LEAN_HALF_WIDTH_IN_SPACES` away count, so a leaning stroke fills one column.

    Attributes:
        first_row: The page row of the first row of `ink`.
        ink: One row per page row from `first_row` down, one column per searched column.
    """

    first_row: int
    ink: InkMask


def find_staff_bar_lines(*, ink: InkMask, staff_in_system: StaffInSystem) -> StaffBarLines:
    """Find the bar lines of a staff.

    Args:
        ink: The page's ink mask.
        staff_in_system: The staff and its neighbours in its system.

    Returns:
        The bar lines that end a measure, and whether the last one closes the staff.
    """
    staff = staff_in_system.staff
    staff_space = line_gap(staff.staff)
    lean_half_width = round(LEAN_HALF_WIDTH_IN_SPACES * staff_space)
    columns = _search_columns(page_width=ink.shape[1], staff=staff, lean_half_width=lean_half_width)
    bands = _bands_around_staff(staff_in_system=staff_in_system, columns=columns)
    scan = _ColumnScan(columns=columns, lean_half_width=lean_half_width)
    leaning_ink = _leaning_ink_in_bands(ink=ink, scan=scan, bands=bands)
    is_joined_below_column = _joined_flags(leaning_ink=leaning_ink, gap=bands.gap_below)
    is_bar_line_column = _bar_line_column_flags(
        leaning_ink=leaning_ink, bands=bands, is_joined_below_column=is_joined_below_column
    )
    strokes = _strokes_from_columns(
        bar_line_columns=columns[is_bar_line_column],
        joined_columns=columns[is_bar_line_column & is_joined_below_column],
        lean_half_width=lean_half_width,
    )
    staff_ink = staff_ink_of(ink=ink, staff=staff)
    strokes_without_heads = [
        stroke
        for stroke in strokes
        if not has_note_head_on_stroke(staff_ink=staff_ink, stroke=stroke.columns)
    ]
    bar_lines = _merged_double_bar_lines(strokes=strokes_without_heads, staff_space=staff_space)
    opening_line_limit = staff.extent.left + OPENING_LINE_MARGIN_IN_SPACES * staff_space
    measure_bar_lines = tuple(
        bar_line for bar_line in bar_lines if bar_line.left > opening_line_limit
    )
    return StaffBarLines(
        bar_lines=measure_bar_lines,
        ends_with_bar_line=_ends_with_bar_line(
            staff_ink=staff_ink, measure_bar_lines=measure_bar_lines
        ),
    )


def _search_columns(
    *, page_width: int, staff: PlacedStaff, lean_half_width: int
) -> NDArray[np.int64]:
    """The staff's columns, widened so that a stroke at either end is seen whole."""
    first_column = max(staff.extent.left - lean_half_width, 0)
    last_column = min(staff.extent.right + lean_half_width, page_width - 1)
    return np.arange(first_column, last_column + 1, dtype=np.int64)


def _bands_around_staff(
    *, staff_in_system: StaffInSystem, columns: NDArray[np.int64]
) -> _BandsAroundStaff:
    staff = staff_in_system.staff.staff
    staff_space = line_gap(staff)
    top_rows = line_rows_at(staff=staff, line_index=0, columns=columns)
    bottom_rows = line_rows_at(staff=staff, line_index=LINES_PER_STAFF - 1, columns=columns)
    nearest_overhang = round(OVERHANG_NEAREST_IN_SPACES * staff_space)
    furthest_overhang = round(OVERHANG_FURTHEST_IN_SPACES * staff_space)
    gap_above = None
    if staff_in_system.staff_above is not None:
        gap_above = _gap_between(
            upper=staff_in_system.staff_above, lower=staff_in_system.staff, columns=columns
        )
    gap_below = None
    if staff_in_system.staff_below is not None:
        gap_below = _gap_between(
            upper=staff_in_system.staff, lower=staff_in_system.staff_below, columns=columns
        )
    return _BandsAroundStaff(
        staff=_RowBand(tops=top_rows, bottoms=bottom_rows),
        beyond_top=_RowBand(tops=top_rows - furthest_overhang, bottoms=top_rows - nearest_overhang),
        beyond_bottom=_RowBand(
            tops=bottom_rows + nearest_overhang, bottoms=bottom_rows + furthest_overhang
        ),
        gap_above=gap_above,
        gap_below=gap_below,
    )


def _gap_between(*, upper: PlacedStaff, lower: PlacedStaff, columns: NDArray[np.int64]) -> _RowBand:
    """The rows from the upper staff's bottom line to the lower staff's top line."""
    return _RowBand(
        tops=line_rows_at(staff=upper.staff, line_index=LINES_PER_STAFF - 1, columns=columns),
        bottoms=line_rows_at(staff=lower.staff, line_index=0, columns=columns),
    )


def _leaning_ink_in_bands(
    *, ink: InkMask, scan: _ColumnScan, bands: _BandsAroundStaff
) -> _LeaningInk:
    """The leaning ink of the rows that any of the bands covers, kept on the page."""
    all_bands = bands.all_bands()
    last_page_row = ink.shape[0] - 1
    first_row = min(max(int(band.tops.min()), 0) for band in all_bands)
    last_row = max(min(int(band.bottoms.max()), last_page_row) for band in all_bands)
    rows_ink = ink_with_neighbour_columns(
        ink=ink[first_row : last_row + 1], columns=scan.columns, half_width=scan.lean_half_width
    )
    return _LeaningInk(first_row=first_row, ink=rows_ink)


def _ink_share_in_band(*, leaning_ink: _LeaningInk, band: _RowBand) -> NDArray[np.float64]:
    """For each column, the share of the band's rows with ink.

    Rows off the page count as paper; a column whose band is empty has a share of 0.
    """
    row_count = leaning_ink.ink.shape[0]
    rows = np.arange(leaning_ink.first_row, leaning_ink.first_row + row_count, dtype=np.int64)
    is_in_band = (rows[:, np.newaxis] >= band.tops) & (rows[:, np.newaxis] <= band.bottoms)
    ink_rows = (leaning_ink.ink & is_in_band).sum(axis=0)
    band_rows = band.bottoms - band.tops + 1
    shares = np.zeros(band_rows.size, dtype=np.float64)
    has_rows = band_rows > 0
    shares[has_rows] = ink_rows[has_rows] / band_rows[has_rows]
    return shares


def _bar_line_column_flags(
    *,
    leaning_ink: _LeaningInk,
    bands: _BandsAroundStaff,
    is_joined_below_column: NDArray[np.bool_],
) -> NDArray[np.bool_]:
    """Which columns a stroke crosses that covers the staff and does not reach out of it.

    Reaching into a gap is fine where the stroke runs on to the neighbouring staff.
    """
    staff_share = _ink_share_in_band(leaning_ink=leaning_ink, band=bands.staff)
    beyond_top_share = _ink_share_in_band(leaning_ink=leaning_ink, band=bands.beyond_top)
    beyond_bottom_share = _ink_share_in_band(leaning_ink=leaning_ink, band=bands.beyond_bottom)
    covers_staff = staff_share >= STAFF_INK_SHARE
    stays_at_top = _joined_flags(leaning_ink=leaning_ink, gap=bands.gap_above) | (
        beyond_top_share < OVERHANG_INK_SHARE
    )
    stays_at_bottom = is_joined_below_column | (beyond_bottom_share < OVERHANG_INK_SHARE)
    return covers_staff & stays_at_top & stays_at_bottom


def _joined_flags(*, leaning_ink: _LeaningInk, gap: _RowBand | None) -> NDArray[np.bool_]:
    """Which columns have ink through `GAP_INK_SHARE` of the gap; none without a gap."""
    column_count = leaning_ink.ink.shape[1]
    if gap is None:
        # `np.zeros` has no known type for flags with numpy 2.6.
        return np.full(column_count, fill_value=False)
    return _ink_share_in_band(leaning_ink=leaning_ink, band=gap) >= GAP_INK_SHARE


def _strokes_from_columns(
    *,
    bar_line_columns: NDArray[np.int64],
    joined_columns: NDArray[np.int64],
    lean_half_width: int,
) -> list[FoundBarLine]:
    """Group neighbouring bar line columns into strokes.

    Each column took the ink of its neighbours, so a stroke's run of columns is
    `lean_half_width` wider than the stroke on each side.
    """
    if bar_line_columns.size == 0:
        return []
    break_indexes = np.flatnonzero(np.diff(bar_line_columns) > 1) + 1
    strokes: list[FoundBarLine] = []
    for run in np.split(bar_line_columns, break_indexes):
        run_left = int(run[0])
        run_right = int(run[-1])
        center = (run_left + run_right) // 2
        strokes.append(
            FoundBarLine(
                left=min(run_left + lean_half_width, center),
                right=max(run_right - lean_half_width, center),
                is_joined_to_staff_below=bool(np.isin(run, joined_columns).any()),
            )
        )
    return strokes


def _merged_double_bar_lines(
    *, strokes: list[FoundBarLine], staff_space: float
) -> list[FoundBarLine]:
    """Join strokes at most `DOUBLE_BAR_LINE_GAP_IN_SPACES` apart into one bar line."""
    maximum_gap = DOUBLE_BAR_LINE_GAP_IN_SPACES * staff_space
    bar_lines: list[FoundBarLine] = []
    for stroke in strokes:
        is_close_to_previous = bool(bar_lines) and (
            stroke.left - bar_lines[-1].right - 1 <= maximum_gap
        )
        if not is_close_to_previous:
            bar_lines.append(stroke)
            continue
        previous = bar_lines.pop()
        merged_bar_line = FoundBarLine(
            left=previous.left,
            right=stroke.right,
            is_joined_to_staff_below=(
                previous.is_joined_to_staff_below or stroke.is_joined_to_staff_below
            ),
        )
        bar_lines.append(merged_bar_line)
    return bar_lines


def _ends_with_bar_line(
    *, staff_ink: StaffInk, measure_bar_lines: tuple[FoundBarLine, ...]
) -> bool:
    """Whether the last bar line closes the staff: no music between it and the staff's end."""
    if not measure_bar_lines:
        return False
    bar_line_margin = round(BAR_LINE_MARGIN_IN_SPACES * staff_ink.staff_space)
    first_column = measure_bar_lines[-1].right + 1 + bar_line_margin
    last_column = staff_ink.staff.extent.right
    if first_column > last_column:
        return True
    stretch = ColumnRange(left=first_column, right=last_column)
    return not has_music_between_lines(staff_ink=staff_ink, stretch=stretch)

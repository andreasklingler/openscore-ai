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

from app.imaging.page_pixels import InkMask
from app.imaging.staff_geometry import (
    PlacedStaff,
    ink_with_neighbour_columns,
    line_gap,
    line_rows_at,
)
from app.imaging.staff_lines import LINES_PER_STAFF

STAFF_INK_SHARE = 0.9
"""A column is part of a bar line where at least this share of the staff's height is ink."""

GAP_INK_SHARE = 0.9
"""A bar line runs on to the next staff where it covers at least this share of the gap."""

LEAN_HALF_WIDTH_IN_SPACES = 0.25
"""A leaning stroke may drift this far left or right while crossing the staff."""

OVERHANG_BAND_IN_SPACES = (1.0, 2.0)
"""Ink this far above the top line or below the bottom line (nearest, furthest) means the stroke
reaches out of the staff: a stem, not a bar line."""

OVERHANG_INK_SHARE = 0.5
"""A stroke reaches out of the staff where at least this share of the band beyond it is ink."""

HEAD_WINDOW_HALF_WIDTH_IN_SPACES = 0.75
"""Rows beside a stroke are looked at this far left and right of its center for a note head."""

HEAD_EXTRA_WIDTH_IN_SPACES = 0.5
"""A row is wide where its ink near the stroke is this much wider than the stroke."""

HEAD_HEIGHT_IN_SPACES = 0.25
"""A note head sits on a stroke where this many staff spaces of rows in a row are wide."""

HEAD_LINE_MARGIN_IN_SPACES = 0.1
"""Rows this close to a staff line show the line and are skipped when looking for a note head."""

MUSIC_LINE_MARGIN_IN_SPACES = 0.25
"""Rows this close to a staff line are skipped when looking for music. Wider than for note heads:
a thick line spread over a whole stretch of staff would add up to music."""

DOUBLE_BAR_LINE_GAP_IN_SPACES = 1.0
"""Strokes at most this far apart are one bar line (a double or final bar line)."""

OPENING_LINE_MARGIN_IN_SPACES = 1.0
"""A stroke starting this close to the staff's left end opens the system."""

BAR_LINE_MARGIN_IN_SPACES = 0.5
"""Music after the last bar line is looked for from this far right of it."""

MUSIC_INK_IN_SQUARE_SPACES = 0.25
"""Ink between the lines covering this many square staff spaces is music, not a smudge."""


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
    is_bar_line_column = _bar_line_column_flags(leaning_ink=leaning_ink, bands=bands)
    is_joined_below_column = _joined_flags(leaning_ink=leaning_ink, gap=bands.gap_below)
    strokes = _strokes_from_columns(
        bar_line_columns=columns[is_bar_line_column],
        joined_columns=columns[is_bar_line_column & is_joined_below_column],
        lean_half_width=lean_half_width,
    )
    strokes_without_heads = [
        stroke for stroke in strokes if not _has_note_head(ink=ink, staff=staff, stroke=stroke)
    ]
    bar_lines = _merged_double_bar_lines(strokes=strokes_without_heads, staff_space=staff_space)
    opening_line_limit = staff.extent.left + OPENING_LINE_MARGIN_IN_SPACES * staff_space
    measure_bar_lines = tuple(
        bar_line for bar_line in bar_lines if bar_line.left > opening_line_limit
    )
    return StaffBarLines(
        bar_lines=measure_bar_lines,
        ends_with_bar_line=_ends_with_bar_line(
            ink=ink, staff=staff, measure_bar_lines=measure_bar_lines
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
    nearest_overhang, furthest_overhang = (
        round(spaces * staff_space) for spaces in OVERHANG_BAND_IN_SPACES
    )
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
    *, leaning_ink: _LeaningInk, bands: _BandsAroundStaff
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
    stays_at_bottom = _joined_flags(leaning_ink=leaning_ink, gap=bands.gap_below) | (
        beyond_bottom_share < OVERHANG_INK_SHARE
    )
    return covers_staff & stays_at_top & stays_at_bottom


def _joined_flags(*, leaning_ink: _LeaningInk, gap: _RowBand | None) -> NDArray[np.bool_]:
    """Which columns have ink through `GAP_INK_SHARE` of the gap; none without a gap."""
    column_count = leaning_ink.ink.shape[1]
    if gap is None:
        return np.zeros(column_count, dtype=np.bool_)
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


def _has_note_head(*, ink: InkMask, staff: PlacedStaff, stroke: FoundBarLine) -> bool:
    """Whether a note head sits on the stroke, so it is a long stem and not a bar line.

    Between the staff lines, rows beside a bar line hold only the stroke; a filled note head
    makes `HEAD_HEIGHT_IN_SPACES` of rows in a row wider. Rows next to a line are skipped, so a
    head on a line still counts as one run.
    """
    staff_space = line_gap(staff.staff)
    center = (stroke.left + stroke.right) // 2
    rows = _rows_between_lines(
        staff=staff,
        column=center,
        line_margin=round(HEAD_LINE_MARGIN_IN_SPACES * staff_space),
    )
    window_half_width = round(HEAD_WINDOW_HALF_WIDTH_IN_SPACES * staff_space)
    first_column = max(center - window_half_width, 0)
    last_column = min(center + window_half_width, ink.shape[1] - 1)
    ink_per_row = ink[rows, first_column : last_column + 1].sum(axis=1)
    stroke_width = stroke.right - stroke.left + 1
    is_wide_row = ink_per_row > stroke_width + HEAD_EXTRA_WIDTH_IN_SPACES * staff_space
    return _longest_true_run(is_wide_row) >= HEAD_HEIGHT_IN_SPACES * staff_space


def _rows_between_lines(*, staff: PlacedStaff, column: int, line_margin: int) -> NDArray[np.int64]:
    """The rows from the staff's top to its bottom line at a column.

    Rows within `line_margin` of a line are left out.
    """
    columns = np.array([column], dtype=np.int64)
    line_rows = np.array(
        [
            line_rows_at(staff=staff.staff, line_index=line_index, columns=columns)[0]
            for line_index in range(LINES_PER_STAFF)
        ],
        dtype=np.int64,
    )
    rows = np.arange(line_rows[0], line_rows[-1] + 1, dtype=np.int64)
    distance_to_nearest_line = np.abs(rows[:, np.newaxis] - line_rows).min(axis=1)
    return rows[distance_to_nearest_line > line_margin]


def _longest_true_run(flags: NDArray[np.bool_]) -> int:
    """The length of the longest run of True values."""
    longest_run = 0
    current_run = 0
    for flag in flags:
        current_run = current_run + 1 if flag else 0
        longest_run = max(longest_run, current_run)
    return longest_run


def _merged_double_bar_lines(
    *, strokes: list[FoundBarLine], staff_space: float
) -> list[FoundBarLine]:
    """Join strokes at most `DOUBLE_BAR_LINE_GAP_IN_SPACES` apart into one bar line."""
    maximum_gap = DOUBLE_BAR_LINE_GAP_IN_SPACES * staff_space
    bar_lines: list[FoundBarLine] = []
    for stroke in strokes:
        if bar_lines and stroke.left - bar_lines[-1].right - 1 <= maximum_gap:
            previous = bar_lines.pop()
            stroke = FoundBarLine(
                left=previous.left,
                right=stroke.right,
                is_joined_to_staff_below=(
                    previous.is_joined_to_staff_below or stroke.is_joined_to_staff_below
                ),
            )
        bar_lines.append(stroke)
    return bar_lines


def _ends_with_bar_line(
    *, ink: InkMask, staff: PlacedStaff, measure_bar_lines: tuple[FoundBarLine, ...]
) -> bool:
    """Whether the last bar line closes the staff: no music between it and the staff's end."""
    if not measure_bar_lines:
        return False
    staff_space = line_gap(staff.staff)
    first_column = measure_bar_lines[-1].right + 1 + round(BAR_LINE_MARGIN_IN_SPACES * staff_space)
    last_column = staff.extent.right
    if first_column > last_column:
        return True
    columns = np.arange(first_column, last_column + 1, dtype=np.int64)
    return not _has_music(ink=ink, staff=staff, columns=columns)


def _has_music(*, ink: InkMask, staff: PlacedStaff, columns: NDArray[np.int64]) -> bool:
    """Whether the columns hold ink between the staff lines, more than a smudge."""
    staff_space = line_gap(staff.staff)
    line_margin = round(MUSIC_LINE_MARGIN_IN_SPACES * staff_space)
    line_rows = np.array(
        [
            line_rows_at(staff=staff.staff, line_index=line_index, columns=columns)
            for line_index in range(LINES_PER_STAFF)
        ],
        dtype=np.int64,
    )
    last_page_row = ink.shape[0] - 1
    first_row = max(int(line_rows[0].min()), 0)
    last_row = min(int(line_rows[-1].max()), last_page_row)
    rows = np.arange(first_row, last_row + 1, dtype=np.int64)
    distance_to_nearest_line = np.abs(rows[np.newaxis, :, np.newaxis] - line_rows[:, np.newaxis, :])
    is_between_lines = (
        (rows[:, np.newaxis] >= line_rows[0])
        & (rows[:, np.newaxis] <= line_rows[-1])
        & (distance_to_nearest_line.min(axis=0) > line_margin)
    )
    music_ink = ink[first_row : last_row + 1][:, columns] & is_between_lines
    return int(music_ink.sum()) >= MUSIC_INK_IN_SQUARE_SPACES * staff_space**2

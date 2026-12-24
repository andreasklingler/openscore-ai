"""Ink between the lines of a staff: a note head on a stroke, or music in a stretch of staff.

Rows on and right next to a staff line show the line itself, so both tests skip them. How many
rows that is depends on how thick the staff's lines are drawn, which is measured once per staff.
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.imaging.pixels.page_pixels import (
    InkMask,
)
from app.imaging.pixels.staff_geometry import (
    ColumnRange,
    PlacedStaff,
    line_gap,
    line_rows_at,
)
from app.imaging.pixels.staff_lines import (
    LINES_PER_STAFF,
)

HEAD_LINE_SPARE_ROWS = 1
"""Rows beyond half a line's thickness skipped as the line when looking for a note head. Few, so
a head on the bottom line keeps enough rows above it."""

MUSIC_LINE_SPARE_ROWS = 2
"""Rows beyond half a line's thickness skipped as the line when looking for music. One more than
for note heads: on a long empty stretch a hand-drawn or scanned line drifts a pixel off its
fitted course, and that ink would add up."""

LINE_SEARCH_HALF_HEIGHT_IN_SPACES = 0.25
"""A line's thickness is measured over rows up to this far above and below its center."""

HEAD_WINDOW_HALF_WIDTH_IN_SPACES = 0.75
"""Rows beside a stroke are looked at this far left and right of its center for a note head."""

HEAD_EXTRA_WIDTH_IN_SPACES = 0.5
"""A row is wide where its ink near the stroke is this much wider than the stroke."""

HEAD_HEIGHT_IN_SPACES = 0.25
"""A note head sits on a stroke where a run of wide rows is at least this many staff spaces tall."""

MUSIC_INK_IN_SQUARE_SPACES = 0.15
"""Ink between the lines covering this many square staff spaces is music, not a smudge. A whole
rest hanging from a line is about 0.4 square spaces."""


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffInk:
    """A page's ink seen from one staff.

    Attributes:
        ink: The page's ink mask.
        staff: The staff.
        line_thickness: How many rows of ink the staff's lines usually have.
    """

    ink: InkMask
    staff: PlacedStaff
    line_thickness: int

    @property
    def staff_space(self) -> float:
        """The staff's usual distance between two neighbouring lines, in pixels."""
        return line_gap(self.staff.staff)


@dataclass(frozen=True, slots=True, kw_only=True)
class _RowsBetweenLines:
    """Which rows of some columns lie between the staff lines, clear of the lines.

    Attributes:
        first_row: The page row of the first row of `mask`.
        mask: One row per page row from `first_row` down, one column per looked-at column.
    """

    first_row: int
    mask: NDArray[np.bool_]


def staff_ink_of(*, ink: InkMask, staff: PlacedStaff) -> StaffInk:
    """Measure how thick the staff's lines are drawn and keep the page's ink with it."""
    return StaffInk(ink=ink, staff=staff, line_thickness=_line_thickness(ink=ink, staff=staff))


def has_note_head_on_stroke(*, staff_ink: StaffInk, stroke: ColumnRange) -> bool:
    """Whether a note head sits on a vertical stroke, so it is a long stem.

    Between the staff lines, rows beside a bar line hold only the stroke; a filled note head
    makes `HEAD_HEIGHT_IN_SPACES` of rows in a row wider. Rows on the lines are skipped, so a
    head on a line still counts as one run.
    """
    staff_space = staff_ink.staff_space
    center_column = np.array([stroke.center], dtype=np.int64)
    between_lines = _rows_between_lines(
        staff_ink=staff_ink,
        columns=center_column,
        line_margin=staff_ink.line_thickness // 2 + HEAD_LINE_SPARE_ROWS,
    )
    rows = between_lines.first_row + np.flatnonzero(between_lines.mask[:, 0])
    window_half_width = round(HEAD_WINDOW_HALF_WIDTH_IN_SPACES * staff_space)
    first_column = max(stroke.center - window_half_width, 0)
    last_column = min(stroke.center + window_half_width, staff_ink.ink.shape[1] - 1)
    ink_per_row = staff_ink.ink[rows, first_column : last_column + 1].sum(axis=1)
    is_wide_row = ink_per_row > stroke.width + HEAD_EXTRA_WIDTH_IN_SPACES * staff_space
    return _longest_true_run(is_wide_row) >= HEAD_HEIGHT_IN_SPACES * staff_space


def has_music_between_lines(*, staff_ink: StaffInk, stretch: ColumnRange) -> bool:
    """Whether a stretch of the staff holds ink between its lines, more than a smudge."""
    between_lines = _rows_between_lines(
        staff_ink=staff_ink,
        columns=stretch.columns(),
        line_margin=staff_ink.line_thickness // 2 + MUSIC_LINE_SPARE_ROWS,
    )
    row_count = between_lines.mask.shape[0]
    ink_rows = staff_ink.ink[between_lines.first_row : between_lines.first_row + row_count]
    music_ink = ink_rows[:, stretch.left : stretch.right + 1] & between_lines.mask
    return int(music_ink.sum()) >= MUSIC_INK_IN_SQUARE_SPACES * staff_ink.staff_space**2


def _line_rows(*, staff: PlacedStaff, columns: NDArray[np.int64]) -> NDArray[np.int64]:
    """The center row of each line at each column: one row of the result per line."""
    return np.array(
        [
            line_rows_at(staff=staff.staff, line_index=line_index, columns=columns)
            for line_index in range(LINES_PER_STAFF)
        ],
        dtype=np.int64,
    )


def _line_thickness(*, ink: InkMask, staff: PlacedStaff) -> int:
    """How many rows of ink a line of the staff usually has, in the median column."""
    columns = ColumnRange(left=staff.extent.left, right=staff.extent.right).columns()
    line_rows = _line_rows(staff=staff, columns=columns)
    half_height = round(LINE_SEARCH_HALF_HEIGHT_IN_SPACES * line_gap(staff.staff))
    last_page_row = ink.shape[0] - 1
    ink_rows_per_line = np.zeros(line_rows.shape, dtype=np.int64)
    for row_offset in range(-half_height, half_height + 1):
        shifted_rows = np.clip(line_rows + row_offset, 0, last_page_row)
        ink_rows_per_line += ink[shifted_rows, columns]
    return int(np.median(ink_rows_per_line))


def _rows_between_lines(
    *, staff_ink: StaffInk, columns: NDArray[np.int64], line_margin: int
) -> _RowsBetweenLines:
    """The rows from the top to the bottom line at each column, clear of every line.

    A row is clear where it lies further than `line_margin` from each line's center row.
    """
    line_rows = _line_rows(staff=staff_ink.staff, columns=columns)
    last_page_row = staff_ink.ink.shape[0] - 1
    first_row = max(int(line_rows[0].min()), 0)
    last_row = min(int(line_rows[-1].max()), last_page_row)
    rows = np.arange(first_row, last_row + 1, dtype=np.int64)[:, np.newaxis]
    is_inside_staff = (rows >= line_rows[0]) & (rows <= line_rows[-1])
    is_clear_of_lines = np.ones(is_inside_staff.shape, dtype=np.bool_)
    for single_line_rows in line_rows:
        is_clear_of_lines &= np.abs(rows - single_line_rows) > line_margin
    return _RowsBetweenLines(first_row=first_row, mask=is_inside_staff & is_clear_of_lines)


def _longest_true_run(flags: NDArray[np.bool_]) -> int:
    """The length of the longest run of True values."""
    longest_run = 0
    current_run = 0
    for flag in flags:
        current_run = current_run + 1 if flag else 0
        longest_run = max(longest_run, current_run)
    return longest_run

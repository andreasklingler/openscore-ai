"""Follow pen strokes down a window of the page, from its first to its last row."""

import numpy as np
from numpy.typing import NDArray

from app.imaging.pixels.page_pixels import (
    InkMask,
)


def strokes_through_window(*, window_ink: InkMask, maximum_break: int) -> InkMask:
    """Keep only the ink of strokes that run from the window's first row to its last row.

    Ink that a stroke merely touches (a label, a hook, half a clef) ends before one of the two
    rows and is dropped, except in the rows where it touches the stroke.

    Args:
        window_ink: The ink of the window, at least one row and one column.
        maximum_break: A stroke may be interrupted for this many rows and still be one stroke.

    Returns:
        A mask of the window's size; empty when no stroke runs all the way through.
    """
    reached_from_top = _ink_reached_from_first_row(window_ink=window_ink, reach=maximum_break + 1)
    reached_both_ways_upside_down = _ink_reached_from_first_row(
        window_ink=reached_from_top[::-1], reach=maximum_break + 1
    )
    return reached_both_ways_upside_down[::-1]


def usual_stroke_count(through_strokes: InkMask) -> int:
    """How many strokes lie side by side in the median row of `strokes_through_window`."""
    stroke_count_per_row = _is_run_start(through_strokes).sum(axis=1)
    return int(np.median(stroke_count_per_row))


def left_edge_of_stroke(*, through_strokes: InkMask, stroke_index: int) -> NDArray[np.float64]:
    """The left edge of one of the strokes side by side in `strokes_through_window`.

    Args:
        through_strokes: The strokes that run through the window.
        stroke_index: Which stroke, counted from 0 at the left.

    Returns:
        A column for every row of the window. Rows with fewer strokes (a break, or a staff line
        that joins two strokes) are bridged from the rows above and below them. Empty when no
        row has that many strokes.
    """
    is_run_start = _is_run_start(through_strokes)
    run_numbers = np.cumsum(is_run_start, axis=1)
    is_stroke_start = is_run_start & (run_numbers == stroke_index + 1)
    rows_with_stroke = np.flatnonzero(is_stroke_start.any(axis=1))
    if rows_with_stroke.size == 0:
        return np.zeros(0, dtype=np.float64)
    left_columns = is_stroke_start[rows_with_stroke].argmax(axis=1)
    all_rows = np.arange(through_strokes.shape[0], dtype=np.float64)
    known_rows = np.array(rows_with_stroke, dtype=np.float64)
    known_columns = np.array(left_columns, dtype=np.float64)
    left_edge = np.interp(all_rows, known_rows, known_columns)
    return left_edge.astype(np.float64)


def _ink_reached_from_first_row(*, window_ink: InkMask, reach: int) -> InkMask:
    """The ink connected to the window's first rows by going down only.

    In each row, a run of ink is reached when it touches, also diagonally, ink reached in one of
    the `reach` rows above it.
    """
    reached_ink = np.zeros_like(window_ink)
    reached_ink[:reach] = window_ink[:reach]
    is_run_start = _is_run_start(window_ink)
    for row in range(reach, window_ink.shape[0]):
        reached_columns_above = reached_ink[row - reach : row].any(axis=0)
        touching_ink = window_ink[row] & _with_neighbours(reached_columns_above)
        run_numbers = np.cumsum(is_run_start[row])
        reached_run_numbers = np.unique(run_numbers[touching_ink])
        reached_ink[row] = window_ink[row] & np.isin(run_numbers, reached_run_numbers)
    return reached_ink


def _is_run_start(ink: InkMask) -> InkMask:
    """Which pixels start a run of ink in their row: ink with paper or the edge to the left."""
    is_run_start = ink.copy()
    is_run_start[:, 1:] &= ~ink[:, :-1]
    return is_run_start


def _with_neighbours(columns: NDArray[np.bool_]) -> NDArray[np.bool_]:
    """The marked columns and the columns right beside them."""
    widened_columns = columns.copy()
    widened_columns[1:] |= columns[:-1]
    widened_columns[:-1] |= columns[1:]
    return widened_columns

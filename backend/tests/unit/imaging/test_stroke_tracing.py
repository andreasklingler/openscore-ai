import numpy as np

from app.imaging.page_pixels import InkMask
from app.imaging.stroke_tracing import strokes_through_window, usual_stroke_count


def _ink_from_rows(rows: list[str]) -> InkMask:
    """Read a window drawn with `#` for ink and `.` for paper."""
    return np.array([[character == "#" for character in row] for row in rows], dtype=np.bool_)


def test_a_stroke_through_the_window_is_kept_and_a_shorter_one_dropped() -> None:
    window_ink = _ink_from_rows(["#..#", "#..#", "#...", "#..."])

    through_strokes = strokes_through_window(window_ink=window_ink, maximum_break=0)

    assert through_strokes.tolist() == _ink_from_rows(["#...", "#...", "#...", "#..."]).tolist()


def test_a_stroke_may_lean() -> None:
    window_ink = _ink_from_rows(["#...", ".#..", "..#.", "...#"])

    through_strokes = strokes_through_window(window_ink=window_ink, maximum_break=0)

    assert through_strokes.tolist() == window_ink.tolist()


def test_a_branch_that_ends_inside_the_window_is_dropped() -> None:
    window_ink = _ink_from_rows([".#..", ".##.", ".#.#", ".#.."])

    through_strokes = strokes_through_window(window_ink=window_ink, maximum_break=0)

    assert through_strokes.tolist() == _ink_from_rows([".#..", ".##.", ".#..", ".#.."]).tolist()


def test_a_stroke_with_a_short_break_is_kept() -> None:
    window_ink = _ink_from_rows(["#", "#", ".", "#", "#"])

    through_strokes = strokes_through_window(window_ink=window_ink, maximum_break=1)

    assert through_strokes.tolist() == window_ink.tolist()


def test_a_stroke_with_a_longer_break_is_dropped() -> None:
    window_ink = _ink_from_rows(["#", "#", ".", ".", "#", "#"])

    through_strokes = strokes_through_window(window_ink=window_ink, maximum_break=1)

    assert not through_strokes.any()


def test_usual_stroke_count_ignores_a_row_where_strokes_touch() -> None:
    through_strokes = _ink_from_rows(["#.#", "#.#", "###", "#.#"])

    assert usual_stroke_count(through_strokes) == 2


def test_an_empty_window_has_no_strokes() -> None:
    assert usual_stroke_count(_ink_from_rows(["...", "..."])) == 0

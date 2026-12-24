"""Read the position of a note outside its staff by counting its short ledger lines.

Below and above the five lines, hand writers rarely keep the staff's line spacing: a head hanging
under the bottom line may sit as far down as one on the next position. Its distance from the
staff therefore does not tell D from C or B from A. The short lines do: none, one through the
head, or one between the head and the staff.

The head is found first, from how notes are written: it is solid ink at one end of the stem, to
the left of it where the stem goes up and to the right where it goes down (flags go right as
well, so the lower left end is looked at first). Only then are its short lines counted.

Only filled heads are read; a hollow head's rim looks like a short line.
"""

import itertools
from dataclasses import dataclass

from app.imaging.notes.ledger_heads import head_of
from app.imaging.notes.ledger_window import (
    SHORT_LINE_MAXIMUM_THICKNESS_IN_SPACES,
    SHORT_LINE_STICKS_OUT_IN_SPACES,
    Head,
    Side,
    StaffLines,
    Window,
    bands_of,
)
from app.imaging.notes.note_heads import HALF_SPACES_PER_SPACE, PixelBox
from app.imaging.pixels.page_pixels import InkMask
from app.imaging.pixels.staff_lines import Staff

WINDOW_SIDE_IN_SPACES = 2.0
"""How far beside the box the ink is looked at."""

WINDOW_END_IN_SPACES = 3.0
"""How far above and below the box the ink is looked at: the AI's boxes are rough."""


SHORT_LINE_MINIMUM_WIDTH_IN_SPACES = 1.0
"""A short line runs at least this far along a row."""


FIRST_ROW_IN_SPACES = 0.2
"""Rows closer to the outer staff line than this belong to that line."""

LINE_STEP_MINIMUM_IN_SPACES = 0.5
"""The least distance of the first short line from the staff, and of each one from the last."""

LINE_STEP_MAXIMUM_IN_SPACES = 1.45
"""The largest such distance."""

HEAD_ON_LINE_MAXIMUM_DISTANCE_IN_SPACES = 0.45
"""A head whose middle is this close to the outermost short line has the line through it."""

HEAD_BEYOND_STAFF_MINIMUM_IN_SPACES = 0.4
"""A head closer to the outer staff line than this sits on that line, not outside the staff."""

HEAD_BEYOND_LINE_MAXIMUM_IN_SPACES = 1.3
"""A head further out than this from the outermost short line has one that was not found."""

HEAD_WITHOUT_LINE_MAXIMUM_IN_SPACES = 0.85
"""A head further out than this with no short line may have one that was not seen, so it is not
taken to be just outside the staff, unless it is plain."""

PLAIN_HEAD_WITHOUT_LINE_MAXIMUM_IN_SPACES = 1.2
"""How far a plain head hangs from the staff at most: writers often leave a gap."""

PLAIN_HEAD_MAXIMUM_WIDTH_IN_SPACES = 1.15
"""A head with a line through it is wider than this in some row, so a narrower one is plain."""

STAFF_REACH_IN_SPACES = 4.0
"""Staves this close to the box may be the note's staff. Only one of them should be able to
count the note's short lines: seen from another staff, the lines do not add up."""

STAFF_LINE_SEARCH_IN_SPACES = 0.6
"""A staff line is looked for this far from where the page's staves put it, because a curved or
slanted line can leave them by half a space."""

STAFF_LINE_SPAN_IN_SPACES = 3.0
"""The ink of a staff line is checked this far to each side of the note."""

STAFF_LINE_MINIMUM_FILL = 0.8
"""A row of a staff line has at least this share of ink there; a short line fills less."""


TOP_LINE_POSITION = 8


@dataclass(frozen=True, slots=True, kw_only=True)
class OutsideNote:
    """What the page shows for a note outside its staff.

    Attributes:
        position: The staff position, as `staff_position` counts it; None if a head is there but
            its short lines could not be counted.
    """

    position: int | None


def read_outside_note(
    *, ink: InkMask, staves: tuple[Staff, ...], box: PixelBox
) -> OutsideNote | None:
    """Read a filled note head outside its staff from its short lines.

    Args:
        ink: The page's ink mask.
        staves: The page's staves.
        box: The note's box, in pixels.

    Returns:
        None if the box does not clearly show a head outside one staff, so the note is left to
        the other measurement; otherwise the finding, whose position is None when the short
        lines could not be counted.
    """
    staves_nearby = [
        staff
        for staff in staves
        if _distance_in_spaces(staff=staff, box=box) <= STAFF_REACH_IN_SPACES
    ]
    if not staves_nearby:
        return None
    nearest_staff = min(staves_nearby, key=lambda staff: _distance_in_spaces(staff=staff, box=box))
    window = _window_around(ink=ink, box=box, line_gap=nearest_staff.line_gap_at(box.center_x))
    head = head_of(window)
    if head is None:
        return None
    head_y = window.origin[1] + head.rows.center
    lines = [_staff_lines_at(ink=ink, staff=staff, x=box.center_x) for staff in staves_nearby]
    distances = [_beyond_staff(lines=staff_lines, y=head_y)[0] for staff_lines in lines]
    if min(distances) < HEAD_BEYOND_STAFF_MINIMUM_IN_SPACES:
        return None
    positions = [
        _position_beside(window=window, head=head, lines=staff_lines) for staff_lines in lines
    ]
    counted = [position for position in positions if position is not None]
    return OutsideNote(position=counted[0] if len(counted) == 1 else None)


def _distance_in_spaces(*, staff: Staff, box: PixelBox) -> float:
    """How far the box's near end is from the staff; a stem makes its middle say little."""
    line_ys = staff.line_ys_at(box.center_x)
    gap_between = max(line_ys[0] - box.bottom, box.top - line_ys[-1], 0)
    return gap_between / staff.line_gap_at(box.center_x)


def _staff_lines_at(*, ink: InkMask, staff: Staff, x: float) -> StaffLines:
    """The staff's outer lines at this place, moved onto the ink of a line close by."""
    line_ys = staff.line_ys_at(x)
    line_gap = staff.line_gap_at(x)
    span = round(STAFF_LINE_SPAN_IN_SPACES * line_gap)
    search = round(STAFF_LINE_SEARCH_IN_SPACES * line_gap)
    columns = ink[:, max(0, round(x) - span) : round(x) + span]
    outer_ys: list[float] = []
    for line_y in (line_ys[0], line_ys[-1]):
        first_row = max(0, round(line_y) - search)
        filled = columns[first_row : round(line_y) + search + 1].mean(axis=1)
        bands = bands_of(tuple((filled >= STAFF_LINE_MINIMUM_FILL).tolist()))
        centers = [first_row + band.center for band in bands]
        outer_ys.append(min(centers, key=lambda center: abs(center - line_y), default=line_y))
    return StaffLines(top_y=outer_ys[0], bottom_y=outer_ys[1], line_gap=line_gap)


def _beyond_staff(*, lines: StaffLines, y: float) -> tuple[float, Side]:
    """How far a height lies outside the staff's five lines, in spaces, and on which side."""
    below = y - lines.bottom_y
    above = lines.top_y - y
    side = Side.BELOW if below >= above else Side.ABOVE
    return max(below, above) / lines.line_gap, side


def _window_around(*, ink: InkMask, box: PixelBox, line_gap: float) -> Window:
    side = round(WINDOW_SIDE_IN_SPACES * line_gap)
    end = round(WINDOW_END_IN_SPACES * line_gap)
    left = max(0, box.left - side)
    top = max(0, box.top - end)
    return Window(
        ink=ink[top : box.bottom + end, left : box.right + side],
        origin=(left, top),
        box=PixelBox(
            left=box.left - left,
            top=box.top - top,
            right=box.right - left,
            bottom=box.bottom - top,
        ),
        line_gap=line_gap,
    )


def _position_beside(*, window: Window, head: Head, lines: StaffLines) -> int | None:
    """The head's staff position counted from this staff; None if the lines do not add up."""
    head_distance, side = _beyond_staff(lines=lines, y=window.origin[1] + head.rows.center)
    outer_line_y = (lines.bottom_y if side is Side.BELOW else lines.top_y) - window.origin[1]
    beside = _Beside(head=head, outer_line_y=outer_line_y, side=side, line_gap=lines.line_gap)
    line_distances = [
        distance
        for distance in _short_line_distances(window=window, beside=beside)
        if distance <= head_distance + HEAD_ON_LINE_MAXIMUM_DISTANCE_IN_SPACES
    ]
    steps = _steps_beyond_staff(
        head_distance=head_distance,
        line_distances=line_distances,
        is_plain=_is_plain_head(window=window, head=head),
    )
    if steps is None:
        return None
    return -steps if side is Side.BELOW else TOP_LINE_POSITION + steps


@dataclass(frozen=True, slots=True, kw_only=True)
class _Beside:
    """One side of a staff near a head: its outer line, in window rows, and how to count."""

    head: Head
    outer_line_y: float
    side: Side
    line_gap: float


def _is_plain_head(*, window: Window, head: Head) -> bool:
    """Whether no row of the head is wide enough to have a line through it."""
    widest = PLAIN_HEAD_MAXIMUM_WIDTH_IN_SPACES * window.line_gap
    return all(
        run.height <= widest
        for row in range(head.rows.first_row, head.rows.last_row + 1)
        for run in bands_of(tuple(window.ink[row].tolist()))
        if run.first_row <= head.right and run.last_row >= head.left
    )


def _short_line_distances(*, window: Window, beside: _Beside) -> list[float]:
    """The distances of the short lines from the outer staff line, nearest first, in spaces."""
    line_gap = beside.line_gap
    outer_row = round(beside.outer_line_y)
    head_distance = (beside.head.rows.center - beside.outer_line_y) * beside.side.value
    first = round(FIRST_ROW_IN_SPACES * line_gap)
    last = round(head_distance + SHORT_LINE_MAXIMUM_THICKNESS_IN_SPACES * line_gap)
    is_line_row: list[bool] = []
    for distance in range(first, last + 1):
        row = outer_row + beside.side.value * distance
        is_line_row.append(
            0 <= row < window.ink.shape[0]
            and _is_short_line_row(row=row, window=window, head=beside.head)
        )
    return [
        (first + band.center) / line_gap
        for band in bands_of(tuple(is_line_row))
        if band.height <= SHORT_LINE_MAXIMUM_THICKNESS_IN_SPACES * line_gap
    ]


def _is_short_line_row(*, row: int, window: Window, head: Head) -> bool:
    """Whether a row has a stroke at the head long enough for a short line.

    In the head's own rows it must also stick out on both sides of the head, so that a wide or
    flat head, or one touching its neighbour, is not taken for a line.
    """
    line_gap = window.line_gap
    center = (head.left + head.right) // 2
    runs = [
        (run.first_row, run.last_row)
        for run in bands_of(tuple(window.ink[row].tolist()))
        if run.first_row <= center <= run.last_row
    ]
    if not runs:
        return False
    left, right = runs[0]
    if right - left + 1 < SHORT_LINE_MINIMUM_WIDTH_IN_SPACES * line_gap:
        return False
    edge = SHORT_LINE_STICKS_OUT_IN_SPACES * line_gap
    is_beside_head = head.rows.first_row - edge <= row <= head.rows.last_row + edge
    return not is_beside_head or (left <= head.left - edge and right >= head.right + edge)


def _steps_beyond_staff(
    *, head_distance: float, line_distances: list[float], is_plain: bool
) -> int | None:
    """How many staff positions the head lies beyond the outer line; None if unclear."""
    steps_between_lines = [far - near for near, far in itertools.pairwise([0.0, *line_distances])]
    if any(
        not LINE_STEP_MINIMUM_IN_SPACES <= step <= LINE_STEP_MAXIMUM_IN_SPACES
        for step in steps_between_lines
    ):
        return None
    without_line_maximum = (
        PLAIN_HEAD_WITHOUT_LINE_MAXIMUM_IN_SPACES
        if is_plain
        else HEAD_WITHOUT_LINE_MAXIMUM_IN_SPACES
    )
    distance_past_last = head_distance - (line_distances[-1] if line_distances else 0.0)
    maximum_distance = (
        HEAD_BEYOND_LINE_MAXIMUM_IN_SPACES if line_distances else without_line_maximum
    )
    if distance_past_last > maximum_distance:
        return None
    line_positions = HALF_SPACES_PER_SPACE * len(line_distances)
    is_on_line = (
        bool(line_distances) and abs(distance_past_last) <= HEAD_ON_LINE_MAXIMUM_DISTANCE_IN_SPACES
    )
    return line_positions if is_on_line else line_positions + 1

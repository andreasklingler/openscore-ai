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
from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum
from functools import partial

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from app.imaging.notes.note_heads import (
    HALF_SPACES_PER_SPACE,
    PixelBox,
    RowBand,
    shapes_of,
)
from app.imaging.pixels.page_pixels import (
    InkMask,
)
from app.imaging.pixels.staff_lines import (
    Staff,
)

HEAD_CORE_SIZE_IN_SPACES = 0.4
"""A head holds a solid square of ink this large; stems, lines and flags are thinner."""

WINDOW_SIDE_IN_SPACES = 2.0
"""How far beside the box the ink is looked at."""

WINDOW_END_IN_SPACES = 3.0
"""How far above and below the box the ink is looked at: the AI's boxes are rough."""

BOX_MARGIN_IN_SPACES = 0.3
"""The head's middle and the stem lie at most this far outside the box."""

STEM_MINIMUM_LENGTH_IN_SPACES = 2.0
STEM_MAXIMUM_LENGTH_IN_SPACES = 6.0
"""Longer vertical strokes are bar lines."""

HEAD_TO_STEM_MAXIMUM_GAP_IN_SPACES = 0.4
"""A head touches its stem."""

HEAD_PAST_STEM_MINIMUM_IN_SPACES = 0.15
"""A head stands out at least this far on its side of the stem."""

HEAD_TO_STEM_END_MAXIMUM_IN_SPACES = 0.8
"""A head sits this close to the end of its stem."""

BEAM_REACH_IN_SPACES = 1.7
"""Ink reaching further than this to the left of a stem's end is a beam, not a head."""

SHORT_LINE_MINIMUM_WIDTH_IN_SPACES = 1.0
"""A short line runs at least this far along a row."""

SHORT_LINE_STICKS_OUT_IN_SPACES = 0.2
"""A line through a head sticks out this far on both sides of it."""

SHORT_LINE_MAXIMUM_THICKNESS_IN_SPACES = 0.55
"""Wide ink thicker than this is a beam or something else, not a short line."""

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

HEAD_MAXIMUM_WIDTH_IN_SPACES = 1.35
"""Wider solid ink is more likely a short line or a beam than a head."""

BEAM_LONGEST_RUN_IN_SPACES = 4.0
"""A run of ink longer than this is a staff line, which says nothing about a beam."""

STEM_COLUMN_MINIMUM_SHARE = 0.8
"""Columns next to the longest stroke belong to the stem if they are about as long."""

HEAD_MINIMUM_WIDTH_IN_SPACES = 0.65
"""Solid ink both narrower than this and as flat as a line is no head."""

TOP_LINE_POSITION = 8


class Side(Enum):
    """Which side of the staff."""

    ABOVE = -1
    BELOW = 1


@dataclass(frozen=True, slots=True, kw_only=True)
class OutsideNote:
    """What the page shows for a note outside its staff.

    Attributes:
        position: The staff position, as `staff_position` counts it; None if a head is there but
            its short lines could not be counted.
    """

    position: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class _StaffLines:
    """The outer lines of a staff where the note is."""

    top_y: float
    bottom_y: float
    line_gap: float


@dataclass(frozen=True, slots=True, kw_only=True)
class _Window:
    """The ink around a note's box, and the box in the window's own coordinates."""

    ink: InkMask
    origin: tuple[int, int]
    box: PixelBox
    line_gap: float


@dataclass(frozen=True, slots=True, kw_only=True)
class _Stem:
    """The note's stem, in window coordinates."""

    left: int
    right: int
    top: int
    bottom: int


@dataclass(frozen=True, slots=True, kw_only=True)
class _Head:
    """A blob of solid ink that may be a note head: its rows and its usual left and right end."""

    rows: RowBand
    left: int
    right: int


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
    head = _head_of(window)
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


def _staff_lines_at(*, ink: InkMask, staff: Staff, x: float) -> _StaffLines:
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
        bands = _bands_of(tuple((filled >= STAFF_LINE_MINIMUM_FILL).tolist()))
        centers = [first_row + band.center for band in bands]
        outer_ys.append(min(centers, key=lambda center: abs(center - line_y), default=line_y))
    return _StaffLines(top_y=outer_ys[0], bottom_y=outer_ys[1], line_gap=line_gap)


def _beyond_staff(*, lines: _StaffLines, y: float) -> tuple[float, Side]:
    """How far a height lies outside the staff's five lines, in spaces, and on which side."""
    below = y - lines.bottom_y
    above = lines.top_y - y
    side = Side.BELOW if below >= above else Side.ABOVE
    return max(below, above) / lines.line_gap, side


def _window_around(*, ink: InkMask, box: PixelBox, line_gap: float) -> _Window:
    side = round(WINDOW_SIDE_IN_SPACES * line_gap)
    end = round(WINDOW_END_IN_SPACES * line_gap)
    left = max(0, box.left - side)
    top = max(0, box.top - end)
    return _Window(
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


def _head_of(window: _Window) -> _Head | None:
    """The head at an end of the note's stem, or the only blob in the box without a stem."""
    size = max(3, round(HEAD_CORE_SIZE_IN_SPACES * window.line_gap))
    stem = _stem_of(window)
    ink = window.ink if stem is None else _without_bare_stem(window=window, stem=stem)
    blobs = [_blob_of(shape) for shape in shapes_of(_solid_ink(ink=ink, size=size))]
    margin = BOX_MARGIN_IN_SPACES * window.line_gap
    box = window.box
    heads = [
        blob
        for blob in blobs
        if box.left - margin <= (blob.left + blob.right) / 2 <= box.right + margin
        and box.top - margin <= blob.rows.center <= box.bottom + margin
    ]
    if stem is None:
        return heads[0] if len(heads) == 1 else None
    for candidates, end_y in _candidates_by_stem_end(window=window, stem=stem, blobs=heads):
        if candidates:
            return _nearest_to(heads=_most_head_like(window=window, blobs=candidates), y=end_y)
    return None


def _candidates_by_stem_end(
    *, window: _Window, stem: _Stem, blobs: list[_Head]
) -> Iterator[tuple[list[_Head], int]]:
    """The blobs that may be the stem's head, with that end of the stem, likeliest first."""
    at_bottom = [blob for blob in blobs if _is_at_height(window=window, blob=blob, y=stem.bottom)]
    at_top = [blob for blob in blobs if _is_at_height(window=window, blob=blob, y=stem.top)]
    right_of_stem = partial(_is_right_of_stem, window=window, stem=stem)
    yield (
        [
            blob
            for blob in at_bottom
            if _is_left_of_stem(window=window, stem=stem, blob=blob)
            and not _is_on_a_beam(window=window, stem=stem, head=blob)
            and not _is_only_a_joint(window=window, blob=blob)
        ],
        stem.bottom,
    )
    yield (
        [
            blob
            for blob in at_top
            if right_of_stem(blob=blob) and not _is_only_a_joint(window=window, blob=blob)
        ],
        stem.top,
    )
    # Some writers put the stem of a note going up on the left of its head.
    thickest_line = SHORT_LINE_MAXIMUM_THICKNESS_IN_SPACES * window.line_gap
    yield (
        [
            blob
            for blob in at_bottom
            if right_of_stem(blob=blob) and blob.rows.height > thickest_line
        ],
        stem.bottom,
    )


def _most_head_like(*, window: _Window, blobs: list[_Head]) -> list[_Head]:
    """Leave out blobs as wide or as flat as a short line, as long as others remain."""
    widest_head = HEAD_MAXIMUM_WIDTH_IN_SPACES * window.line_gap
    thickest_line = SHORT_LINE_MAXIMUM_THICKNESS_IN_SPACES * window.line_gap
    narrow = [blob for blob in blobs if blob.right - blob.left + 1 <= widest_head] or blobs
    return [blob for blob in narrow if blob.rows.height > thickest_line] or narrow


def _nearest_to(*, heads: list[_Head], y: int) -> _Head:
    return min(heads, key=lambda head: abs(head.rows.center - y))


def _without_bare_stem(*, window: _Window, stem: _Stem) -> InkMask:
    """The window's ink without the rows of the stem that hold nothing else.

    A thick stem is solid ink too and would otherwise be part of the head. Most rows of a stem
    are bare, so their usual width is the middle one.
    """
    ink = window.ink.copy()
    stem_runs = [
        (row, run)
        for row in range(stem.top, stem.bottom + 1)
        for run in _bands_of(tuple(ink[row].tolist()))
        if run.first_row <= stem.right + 1 and run.last_row >= stem.left - 1
    ]
    usual_width = np.median([run.height for _, run in stem_runs]) if stem_runs else 0
    for row, run in stem_runs:
        if run.height <= usual_width:
            ink[row, run.first_row : run.last_row + 1] = False
    return ink


def _solid_ink(*, ink: InkMask, size: int) -> InkMask:
    """The ink covered by some square of ink of the given size."""
    solid = np.zeros_like(ink)
    if ink.shape[0] < size or ink.shape[1] < size:
        return solid
    squares = sliding_window_view(ink, (size, size)).all(axis=(2, 3))
    for row_offset, column_offset in itertools.product(range(size), repeat=2):
        solid[
            row_offset : row_offset + squares.shape[0],
            column_offset : column_offset + squares.shape[1],
        ] |= squares
    return solid


def _blob_of(shape: InkMask) -> _Head:
    rows = np.flatnonzero(shape.any(axis=1))
    lefts = [int(np.flatnonzero(shape[row])[0]) for row in rows]
    rights = [int(np.flatnonzero(shape[row])[-1]) for row in rows]
    return _Head(
        rows=RowBand(first_row=int(rows[0]), last_row=int(rows[-1])),
        left=round(float(np.median(lefts))),
        right=round(float(np.median(rights))),
    )


def _stem_of(window: _Window) -> _Stem | None:
    """The longest vertical stroke through the box that is not as long as a bar line."""
    margin = round(BOX_MARGIN_IN_SPACES * window.line_gap)
    # Widened by a pixel to each side, so a slightly slanted stem stays in one column.
    widened = window.ink.copy()
    widened[:, 1:] |= window.ink[:, :-1]
    widened[:, :-1] |= window.ink[:, 1:]
    first_column = max(0, window.box.left - margin)
    last_column = min(widened.shape[1], window.box.right + margin)
    strokes = [
        _Stem(left=column, right=column, top=run.first_row, bottom=run.last_row)
        for column in range(first_column, last_column)
        for run in _bands_of(tuple(widened[:, column].tolist()))
        if run.first_row < window.box.bottom
        and run.last_row > window.box.top
        and STEM_MINIMUM_LENGTH_IN_SPACES * window.line_gap
        <= run.height
        <= STEM_MAXIMUM_LENGTH_IN_SPACES * window.line_gap
    ]
    if not strokes:
        return None
    longest = max(
        strokes,
        key=lambda stroke: (
            min(stroke.bottom, window.box.bottom) - max(stroke.top, window.box.top),
            stroke.bottom - stroke.top,
        ),
    )
    long_columns = {
        stroke.left
        for stroke in strokes
        if stroke.top < longest.bottom
        and stroke.bottom > longest.top
        and stroke.bottom - stroke.top >= STEM_COLUMN_MINIMUM_SHARE * (longest.bottom - longest.top)
    }
    columns = [longest.left]
    while columns[0] - 1 in long_columns:
        columns.insert(0, columns[0] - 1)
    while columns[-1] + 1 in long_columns:
        columns.append(columns[-1] + 1)
    # Widening added a column on each side.
    left = columns[0] + 1
    return _Stem(
        left=left, right=max(left, columns[-1] - 1), top=longest.top, bottom=longest.bottom
    )


def _is_at_height(*, window: _Window, blob: _Head, y: int) -> bool:
    reach = HEAD_TO_STEM_END_MAXIMUM_IN_SPACES * window.line_gap
    return blob.rows.first_row - reach <= y <= blob.rows.last_row + reach


def _is_left_of_stem(*, window: _Window, stem: _Stem, blob: _Head) -> bool:
    """Whether the blob touches the stem and stands out to its left."""
    line_gap = window.line_gap
    return (
        blob.right >= stem.left - HEAD_TO_STEM_MAXIMUM_GAP_IN_SPACES * line_gap
        and blob.left <= stem.left - HEAD_PAST_STEM_MINIMUM_IN_SPACES * line_gap
    )


def _is_right_of_stem(*, window: _Window, stem: _Stem, blob: _Head) -> bool:
    """Whether the blob touches the stem and stands out to its right."""
    line_gap = window.line_gap
    return (
        blob.left <= stem.right + HEAD_TO_STEM_MAXIMUM_GAP_IN_SPACES * line_gap
        and blob.right >= stem.right + HEAD_PAST_STEM_MINIMUM_IN_SPACES * line_gap
    )


def _is_only_a_joint(*, window: _Window, blob: _Head) -> bool:
    """Whether the blob is too small for a head: the joint of a stem with a beam or flag."""
    line_gap = window.line_gap
    return (
        blob.rows.height <= SHORT_LINE_MAXIMUM_THICKNESS_IN_SPACES * line_gap
        and blob.right - blob.left + 1 < HEAD_MINIMUM_WIDTH_IN_SPACES * line_gap
    )


def _is_on_a_beam(*, window: _Window, stem: _Stem, head: _Head) -> bool:
    """Whether ink reaches far to the left of the stem at the blob's height."""
    line_gap = window.line_gap
    margin = round(SHORT_LINE_STICKS_OUT_IN_SPACES * line_gap)
    first_row = max(0, head.rows.first_row - margin)
    for row in range(first_row, min(window.ink.shape[0], head.rows.last_row + margin + 1)):
        for run in _bands_of(tuple(window.ink[row].tolist())):
            if (
                run.first_row <= head.left <= run.last_row
                and run.height <= BEAM_LONGEST_RUN_IN_SPACES * line_gap
                and stem.left - run.first_row > BEAM_REACH_IN_SPACES * line_gap
            ):
                return True
    return False


def _position_beside(*, window: _Window, head: _Head, lines: _StaffLines) -> int | None:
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

    head: _Head
    outer_line_y: float
    side: Side
    line_gap: float


def _is_plain_head(*, window: _Window, head: _Head) -> bool:
    """Whether no row of the head is wide enough to have a line through it."""
    widest = PLAIN_HEAD_MAXIMUM_WIDTH_IN_SPACES * window.line_gap
    return all(
        run.height <= widest
        for row in range(head.rows.first_row, head.rows.last_row + 1)
        for run in _bands_of(tuple(window.ink[row].tolist()))
        if run.first_row <= head.right and run.last_row >= head.left
    )


def _short_line_distances(*, window: _Window, beside: _Beside) -> list[float]:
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
        for band in _bands_of(tuple(is_line_row))
        if band.height <= SHORT_LINE_MAXIMUM_THICKNESS_IN_SPACES * line_gap
    ]


def _is_short_line_row(*, row: int, window: _Window, head: _Head) -> bool:
    """Whether a row has a stroke at the head long enough for a short line.

    In the head's own rows it must also stick out on both sides of the head, so that a wide or
    flat head, or one touching its neighbour, is not taken for a line.
    """
    line_gap = window.line_gap
    center = (head.left + head.right) // 2
    runs = [
        (run.first_row, run.last_row)
        for run in _bands_of(tuple(window.ink[row].tolist()))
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


def _bands_of(is_member: tuple[bool, ...]) -> tuple[RowBand, ...]:
    """The runs of neighbouring members."""
    bands: list[RowBand] = []
    first_row = 0
    for member, rows in itertools.groupby(is_member):
        row_count = sum(1 for _ in rows)
        if member:
            bands.append(RowBand(first_row=first_row, last_row=first_row + row_count - 1))
        first_row += row_count
    return tuple(bands)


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

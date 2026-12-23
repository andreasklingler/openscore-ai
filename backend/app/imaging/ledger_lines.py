"""Read the position of a note outside its staff by counting its short ledger lines.

Below and above the five lines, hand writers rarely keep the staff's line spacing: a head hanging
under the bottom line may sit as far down as one on the next position. Its distance from the
staff therefore does not tell D from C or B from A. The short lines do: none, one through the
head, or one between the head and the staff.

Only filled heads are read; a hollow head's rim looks like a short line.
"""

import itertools
from dataclasses import dataclass
from enum import Enum

import numpy as np

from app.imaging.note_heads import HALF_SPACES_PER_SPACE, PixelBox, RowBand
from app.imaging.page_pixels import InkMask
from app.imaging.staff_lines import Staff

SIDE_MARGIN_IN_SPACES = 0.5
"""A short line sticks out on both sides of its head, so the box is widened by this."""

END_MARGIN_IN_SPACES = 0.25
"""Rows searched beyond the box's far end, because the AI's boxes are rough."""

FIRST_ROW_IN_SPACES = 0.2
"""Rows closer to the outer staff line than this belong to that line."""

SHORT_LINE_MINIMUM_WIDTH_IN_SPACES = 1.0
"""A short line runs at least this far along a row."""

SHORT_LINE_MINIMUM_WIDENING = 1.25
"""A short line starts and ends abruptly: it is this much wider than the ink just before or after
it. A head, however wide, gets wider and narrower gradually."""

SHORT_LINE_EDGE_IN_SPACES = 0.12
"""How far before and after a short line the ink it is compared with lies."""

SHORT_LINE_MAXIMUM_THICKNESS_IN_SPACES = 0.45
"""Wide ink thicker than this is a beam or something else, not a short line."""

HEAD_MINIMUM_WIDTH_IN_SPACES = 0.45
"""A row belongs to a head if its ink runs at least this far; stems are thinner."""

HEAD_MINIMUM_HEIGHT_IN_SPACES = 0.35
"""A head shows at least this many head-wide rows."""

USUAL_HEAD_HALF_HEIGHT_IN_SPACES = 0.45
"""Used to place a head that reaches the outer staff line, whose inner part is not searched."""

STAFF_HEAD_MINIMUM_HEIGHT_IN_SPACES = 0.2
"""This much head-wide ink between or just inside the lines means the head is on the staff."""

STAFF_LINE_HALF_HEIGHT_IN_SPACES = 0.15
"""Rows this close to a staff line belong to the line."""

OTHER_SHAPE_MINIMUM_DISTANCE_IN_SPACES = 1.0
"""Head-wide ink this far behind the head is a flag or a beam; any closer, it is unclear which
of the two is the head."""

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
taken to be just outside the staff."""

STAFF_REACH_IN_SPACES = 4.0
"""Staves this close to the box may be the note's staff. Only one of them should be able to
count the note's short lines: seen from another staff, the lines do not add up."""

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
class _SearchArea:
    """Where to look for a note's head and short lines: its box, on one side of a staff."""

    staff: Staff
    box: PixelBox
    side: Side


@dataclass(frozen=True, slots=True, kw_only=True)
class _RowsBesideStaff:
    """The ink beside one staff: rows counted outward from its outer line."""

    widest_runs: tuple[int, ...]
    first_distance: int
    line_gap: float
    box_near_distance: float

    def spaces_from_line(self, row: float) -> float:
        """The distance of a row from the outer staff line, in staff spaces."""
        return (self.first_distance + row) / self.line_gap


@dataclass(frozen=True, slots=True, kw_only=True)
class _Shapes:
    """The short lines and the head found beside a staff, as rows counted outward."""

    short_lines: tuple[RowBand, ...]
    head: RowBand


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
    if any(_has_head_on_staff(ink=ink, staff=staff, box=box) for staff in staves_nearby):
        return None
    possible_findings = (
        _read_beside_staff(ink=ink, staff=staff, box=box) for staff in staves_nearby
    )
    findings = [finding for finding in possible_findings if finding is not None]
    counted = [finding for finding in findings if finding.position is not None]
    if len(counted) == 1:
        return counted[0]
    if findings and not counted:
        return OutsideNote(position=None)
    return None


def _distance_in_spaces(*, staff: Staff, box: PixelBox) -> float:
    """How far the box's near end is from the staff; a stem makes its middle say little."""
    line_ys = staff.line_ys_at(box.center_x)
    gap_between = max(line_ys[0] - box.bottom, box.top - line_ys[-1], 0)
    return gap_between / staff.line_gap_at(box.center_x)


def _read_beside_staff(*, ink: InkMask, staff: Staff, box: PixelBox) -> OutsideNote | None:
    """Read the box as a note outside this staff."""
    line_ys = staff.line_ys_at(box.center_x)
    line_gap = staff.line_gap_at(box.center_x)
    reach_below = box.bottom - line_ys[-1]
    reach_above = line_ys[0] - box.top
    if max(reach_below, reach_above) < HEAD_BEYOND_STAFF_MINIMUM_IN_SPACES * line_gap:
        return None
    side = Side.BELOW if reach_below >= reach_above else Side.ABOVE
    area = _SearchArea(staff=staff, box=box, side=side)
    columns = _rows_beside_staff(ink=ink, area=area)
    return _outside_note_of(columns=columns, side=side)


def _has_head_on_staff(*, ink: InkMask, staff: Staff, box: PixelBox) -> bool:
    """Whether the box shows head-wide ink on the five lines, away from the lines themselves."""
    line_gap = staff.line_gap_at(box.center_x)
    line_ys = staff.line_ys_at(box.center_x)
    half_line = max(2, round(STAFF_LINE_HALF_HEIGHT_IN_SPACES * line_gap))
    margin = round(SIDE_MARGIN_IN_SPACES * line_gap)
    left = max(0, box.left - margin)
    right = min(ink.shape[1], box.right + margin)
    # Only between the outer lines: what lies outside is read separately.
    first_row = max(box.top, round(line_ys[0]))
    last_row = min(box.bottom, round(line_ys[-1]))
    minimum_height = STAFF_HEAD_MINIMUM_HEIGHT_IN_SPACES * line_gap
    head_rows = 0
    for row in range(max(0, first_row), min(ink.shape[0], last_row)):
        if any(abs(row - line_y) <= half_line for line_y in line_ys):
            continue
        if _widest_run(ink[row, left:right]) >= HEAD_MINIMUM_WIDTH_IN_SPACES * line_gap:
            head_rows += 1
            if head_rows >= minimum_height:
                return True
        else:
            head_rows = 0
    return False


def _rows_beside_staff(*, ink: InkMask, area: _SearchArea) -> _RowsBesideStaff:
    staff = area.staff
    box = area.box
    side = area.side
    line_gap = staff.line_gap_at(box.center_x)
    line_ys = staff.line_ys_at(box.center_x)
    outer_line_y = line_ys[-1] if side is Side.BELOW else line_ys[0]
    far_end_y = box.bottom if side is Side.BELOW else box.top
    near_end_y = box.top if side is Side.BELOW else box.bottom
    near_distance = (near_end_y - outer_line_y) * side.value - END_MARGIN_IN_SPACES * line_gap
    far_distance = (far_end_y - outer_line_y) * side.value + END_MARGIN_IN_SPACES * line_gap
    first_distance = round(FIRST_ROW_IN_SPACES * line_gap)
    margin = round(SIDE_MARGIN_IN_SPACES * line_gap)
    left = max(0, box.left - margin)
    right = min(ink.shape[1], box.right + margin)
    widest_runs: list[int] = []
    for distance in range(first_distance, round(far_distance) + 1):
        row = round(outer_line_y) + side.value * distance
        if not 0 <= row < ink.shape[0]:
            break
        widest_runs.append(_widest_run(ink[row, left:right]))
    return _RowsBesideStaff(
        widest_runs=tuple(widest_runs),
        first_distance=first_distance,
        line_gap=line_gap,
        box_near_distance=near_distance,
    )


def _widest_run(row: InkMask) -> int:
    edges = np.flatnonzero(np.diff(np.concatenate(([False], row, [False])).astype(np.int8)))
    run_lengths = edges[1::2] - edges[::2]
    return int(run_lengths.max(initial=0))


def _outside_note_of(*, columns: _RowsBesideStaff, side: Side) -> OutsideNote | None:
    shapes = _outside_shapes_of(columns)
    if shapes is None:
        return None
    if _distance_from_staff(columns=columns, head=shapes.head) < (
        HEAD_BEYOND_STAFF_MINIMUM_IN_SPACES
    ):
        return None
    steps = _steps_beyond_staff(columns=columns, shapes=shapes)
    if steps is None:
        return OutsideNote(position=None)
    position = -steps if side is Side.BELOW else TOP_LINE_POSITION + steps
    return OutsideNote(position=position)


def _distance_from_staff(*, columns: _RowsBesideStaff, head: RowBand) -> float:
    """How far the head's middle lies from the outer line, in spaces.

    A head that reaches the first searched row may go on across the line, which would make the
    middle of the rows seen lie too far out, so it is placed from its far end instead.
    """
    if head.first_row > 0:
        return columns.spaces_from_line(head.center)
    return columns.spaces_from_line(head.last_row) - USUAL_HEAD_HALF_HEIGHT_IN_SPACES


def _outside_shapes_of(columns: _RowsBesideStaff) -> _Shapes | None:
    """Split the rows into short lines and the head nearest the staff; None if unclear."""
    line_gap = columns.line_gap
    head_width = HEAD_MINIMUM_WIDTH_IN_SPACES * line_gap
    short_lines = _short_lines_of(columns)
    short_line_rows = {
        row for line in short_lines for row in range(line.first_row, line.last_row + 1)
    }
    is_head_row = tuple(
        run >= head_width and row not in short_line_rows
        for row, run in enumerate(columns.widest_runs)
    )
    heads = [
        head
        for head in _joined_across(bands=_bands_of(is_head_row), short_lines=short_lines)
        if head.height >= HEAD_MINIMUM_HEIGHT_IN_SPACES * line_gap
        # Ink short of the box belongs to something else, such as the other staff's notes.
        and columns.first_distance + head.center >= columns.box_near_distance
    ]
    if not heads:
        return None
    nearest_head = heads[0]
    if len(heads) > 1:
        gap_to_next = heads[1].first_row - nearest_head.last_row
        if gap_to_next < OTHER_SHAPE_MINIMUM_DISTANCE_IN_SPACES * line_gap:
            return None
    return _Shapes(short_lines=short_lines, head=nearest_head)


def _short_lines_of(columns: _RowsBesideStaff) -> tuple[RowBand, ...]:
    """The thin, abruptly wider runs of rows: the short ledger lines."""
    line_gap = columns.line_gap
    runs = columns.widest_runs
    edge = max(2, round(SHORT_LINE_EDGE_IN_SPACES * line_gap))
    short_lines: list[RowBand] = []
    # A short line across a head stands out from the head, so look at every width from the
    # least a line can have up to the widest ink.
    minimum_width = round(SHORT_LINE_MINIMUM_WIDTH_IN_SPACES * line_gap)
    for width in range(minimum_width, max(runs, default=0) + 1):
        for band in _bands_of(tuple(run >= width for run in runs)):
            before = runs[band.first_row - edge] if band.first_row >= edge else 0
            after = runs[band.last_row + edge] if band.last_row + edge < len(runs) else 0
            is_thin = band.height <= SHORT_LINE_MAXIMUM_THICKNESS_IN_SPACES * line_gap
            is_abrupt = max(before, after) * SHORT_LINE_MINIMUM_WIDENING <= width
            is_new = all(
                band.first_row > line.last_row or band.last_row < line.first_row
                for line in short_lines
            )
            if is_thin and is_abrupt and is_new:
                short_lines.append(band)
    return tuple(sorted(short_lines, key=lambda line: line.first_row))


def _bands_of(is_member: tuple[bool, ...]) -> tuple[RowBand, ...]:
    """The runs of neighbouring rows that are members."""
    bands: list[RowBand] = []
    first_row = 0
    for member, rows in itertools.groupby(is_member):
        row_count = sum(1 for _ in rows)
        if member:
            bands.append(RowBand(first_row=first_row, last_row=first_row + row_count - 1))
        first_row += row_count
    return tuple(bands)


def _joined_across(
    *, bands: tuple[RowBand, ...], short_lines: tuple[RowBand, ...]
) -> list[RowBand]:
    """Join the pieces of a head that a short line cuts in two."""
    joined: list[RowBand] = []
    for band in bands:
        is_cut_off = joined and any(
            line.first_row == joined[-1].last_row + 1 and line.last_row == band.first_row - 1
            for line in short_lines
        )
        if is_cut_off:
            joined[-1] = RowBand(first_row=joined[-1].first_row, last_row=band.last_row)
        else:
            joined.append(band)
    return joined


def _steps_beyond_staff(*, columns: _RowsBesideStaff, shapes: _Shapes) -> int | None:
    """How many staff positions the head lies beyond the outer line; None if unclear."""
    head_distance = columns.spaces_from_line(shapes.head.center)
    line_distances = [
        columns.spaces_from_line(line.center)
        for line in shapes.short_lines
        if columns.spaces_from_line(line.center)
        <= head_distance + HEAD_ON_LINE_MAXIMUM_DISTANCE_IN_SPACES
    ]
    steps_between_lines = [far - near for near, far in itertools.pairwise([0.0, *line_distances])]
    if any(
        not LINE_STEP_MINIMUM_IN_SPACES <= step <= LINE_STEP_MAXIMUM_IN_SPACES
        for step in steps_between_lines
    ):
        return None
    distance_past_last = head_distance - (line_distances[-1] if line_distances else 0.0)
    maximum_distance = (
        HEAD_BEYOND_LINE_MAXIMUM_IN_SPACES
        if line_distances
        else HEAD_WITHOUT_LINE_MAXIMUM_IN_SPACES
    )
    if distance_past_last > maximum_distance:
        return None
    line_positions = HALF_SPACES_PER_SPACE * len(line_distances)
    is_on_line = (
        bool(line_distances) and abs(distance_past_last) <= HEAD_ON_LINE_MAXIMUM_DISTANCE_IN_SPACES
    )
    return line_positions if is_on_line else line_positions + 1

"""Measure where a note head sits on its staff, inside the box the AI gave for the note.

The box covers the note head and its stem. Inside it, staff and ledger lines and the stem are
removed; the rows that are still wide hold the head. The head's center, measured from the bottom
staff line in half staff spaces, is its staff position: 0 on the bottom line, 1 in the space
above, 8 on the top line, like `staff_position` in the score model. A position near a whole
number is clear; a position near a half (like -0.5) lies between a line and a space.
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.imaging.pixels.page_pixels import (
    InkMask,
)
from app.imaging.pixels.staff_lines import (
    Staff,
)

BOX_MARGIN_IN_SPACES = 0.25
"""The AI's boxes are rough; the box is widened by this share of a staff space on each side."""

LEDGER_LINES_CHECKED = 6
"""Ledger line heights removed above and below the staff, as far as notes usually reach."""

LINE_HALF_THICKNESS_IN_SPACES = 0.08
"""Half the thickness of a staff line, as a share of a staff space."""

STEM_MINIMUM_HEIGHT_IN_SPACES = 1.5
"""A column with more ink than this is a stem (or bar line), not a head: heads are lower."""

HEAD_ROW_MINIMUM_WIDTH_IN_SPACES = 0.5
"""A row belongs to the head if its ink spans at least this width."""

HEAD_TO_SECOND_SHAPE_MINIMUM_RATIO = 2
"""The head must have at least this times the ink of the next largest shape in the box."""

SHAPE_BRIDGE_IN_SPACES = 0.12
"""Ink pieces closer than about twice this share of a staff space belong to one shape."""

HEAD_MINIMUM_HEIGHT_IN_SPACES = 0.35
HEAD_MAXIMUM_HEIGHT_IN_SPACES = 1.6

HALF_SPACES_PER_SPACE = 2
"""Staff positions count lines and spaces, so one staff space is two positions."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RowBand:
    """Rows of a crop, from `first_row` to `last_row`, both included."""

    first_row: int
    last_row: int

    @property
    def height(self) -> int:
        """How many rows the band has."""
        return self.last_row - self.first_row + 1

    @property
    def center(self) -> float:
        """The band's middle row."""
        return (self.first_row + self.last_row) / 2


@dataclass(frozen=True, slots=True, kw_only=True)
class PixelBox:
    """A rectangle on a page image, in pixels: left and top included, right and bottom not."""

    left: int
    top: int
    right: int
    bottom: int

    @property
    def center_x(self) -> float:
        """The horizontal center."""
        return (self.left + self.right) / 2

    @property
    def center_y(self) -> float:
        """The vertical center."""
        return (self.top + self.bottom) / 2


def staff_of_box(*, staves: tuple[Staff, ...], box: PixelBox) -> Staff | None:
    """Find the staff a note's box belongs to.

    Args:
        staves: The page's staves.
        box: The note's box.

    Returns:
        The staff whose lines reach the box's center, counting ledger lines up to
        `LEDGER_LINES_CHECKED`; None if no staff does, or if the box lies between two staves
        that both reach it (the note could belong to either).
    """
    reaching_staves = [staff for staff in staves if _reaches(staff=staff, box=box)]
    if len(reaching_staves) == 1:
        return reaching_staves[0]
    staves_around_box = [staff for staff in reaching_staves if _spans(staff=staff, box=box)]
    if len(staves_around_box) == 1:
        return staves_around_box[0]
    return None


def _reaches(*, staff: Staff, box: PixelBox) -> bool:
    line_ys = staff.line_ys_at(box.center_x)
    reach = LEDGER_LINES_CHECKED * staff.line_gap_at(box.center_x)
    return line_ys[0] - reach <= box.center_y <= line_ys[-1] + reach


def _spans(*, staff: Staff, box: PixelBox) -> bool:
    """Whether the box's center lies within the staff's five lines, give or take a space."""
    line_ys = staff.line_ys_at(box.center_x)
    line_gap = staff.line_gap_at(box.center_x)
    return line_ys[0] - line_gap <= box.center_y <= line_ys[-1] + line_gap


def measured_staff_position(*, ink: InkMask, staff: Staff, box: PixelBox) -> float | None:
    """Measure the staff position of the one note head inside a box.

    Args:
        ink: The page's ink mask.
        staff: The staff the note is written on.
        box: The note's box, in pixels.

    Returns:
        The head's center in half staff spaces above the bottom line, or None if the box does
        not show exactly one head (empty, a smudge, two heads, a head cut off).
    """
    line_gap = staff.line_gap_at(box.center_x)
    crop_box = _widened_box(box=box, line_gap=line_gap, ink=ink)
    crop = ink[crop_box.top : crop_box.bottom, crop_box.left : crop_box.right].copy()
    _remove_lines(crop=crop, crop_box=crop_box, staff=staff)
    _remove_stems(crop=crop, line_gap=line_gap)
    head_band = _head_row_band(crop=crop, line_gap=line_gap)
    if head_band is None:
        return None
    head_center_y = crop_box.top + head_band.center
    bottom_line_y = staff.bottom_line_y_at(box.center_x)
    return (bottom_line_y - head_center_y) / (line_gap / HALF_SPACES_PER_SPACE)


def _widened_box(*, box: PixelBox, line_gap: float, ink: InkMask) -> PixelBox:
    margin = round(BOX_MARGIN_IN_SPACES * line_gap)
    page_height, page_width = ink.shape
    return PixelBox(
        left=max(0, box.left - margin),
        top=max(0, box.top - margin),
        right=min(page_width, box.right + margin),
        bottom=min(page_height, box.bottom + margin),
    )


def _remove_lines(*, crop: InkMask, crop_box: PixelBox, staff: Staff) -> None:
    """Clear staff and ledger line pixels that have no ink right above or below them.

    Ink of a head or ring that crosses a line touches ink above or below the line, so it stays.
    """
    line_gap = staff.line_gap_at(crop_box.center_x)
    half_thickness = max(1, round(LINE_HALF_THICKNESS_IN_SPACES * line_gap))
    crop_height = crop.shape[0]
    for line_y in _line_and_ledger_heights(staff=staff, x=crop_box.center_x):
        center_row = round(line_y) - crop_box.top
        first_row = center_row - half_thickness
        last_row = center_row + half_thickness
        if last_row < 0 or first_row >= crop_height:
            continue
        row_above = first_row - 1
        row_below = last_row + 1
        ink_above = (
            crop[row_above]
            if 0 <= row_above < crop_height
            else np.zeros(crop.shape[1], dtype=np.bool_)
        )
        ink_below = (
            crop[row_below]
            if 0 <= row_below < crop_height
            else np.zeros(crop.shape[1], dtype=np.bool_)
        )
        touches_other_ink = ink_above | ink_below
        for row in range(max(0, first_row), min(crop_height, last_row + 1)):
            crop[row] &= touches_other_ink


def _line_and_ledger_heights(*, staff: Staff, x: float) -> list[float]:
    line_ys = staff.line_ys_at(x)
    line_gap = staff.line_gap_at(x)
    ledger_ys_above = [
        line_ys[0] - line_gap * count for count in range(1, LEDGER_LINES_CHECKED + 1)
    ]
    ledger_ys_below = [
        line_ys[-1] + line_gap * count for count in range(1, LEDGER_LINES_CHECKED + 1)
    ]
    return [*ledger_ys_above, *line_ys, *ledger_ys_below]


def _remove_stems(*, crop: InkMask, line_gap: float) -> None:
    """Clear columns with more ink than a head is high: stems and bar lines."""
    ink_per_column: NDArray[np.int64] = crop.sum(axis=0)
    is_stem_column = ink_per_column >= STEM_MINIMUM_HEIGHT_IN_SPACES * line_gap
    crop[:, is_stem_column] = False


def _head_row_band(*, crop: InkMask, line_gap: float) -> RowBand | None:
    """Find the rows of the one note head left in the crop.

    The head is the largest connected ink shape. Removing a line can cut a head that crosses it
    into pieces, so pieces closer than a small gap count as one shape. The shape's rows that are
    at least a head row wide form the band; stem rests and flags attached to it are narrower.

    Returns:
        The first and last row of the head, or None if there is no head-sized shape, or a
        second shape nearly as large (two heads, or a head and a smudge).
    """
    bridge_radius = max(1, round(SHAPE_BRIDGE_IN_SPACES * line_gap))
    bridged_ink = _grown_by(mask=crop, radius=bridge_radius)
    bridged_shapes = shapes_of(bridged_ink)
    shapes = [bridged_shape & crop for bridged_shape in bridged_shapes]
    shapes.sort(key=lambda shape: int(shape.sum()), reverse=True)
    if not shapes:
        return None
    largest_shape = shapes[0]
    if (
        len(shapes) > 1
        and shapes[1].sum() * HEAD_TO_SECOND_SHAPE_MINIMUM_RATIO > largest_shape.sum()
    ):
        return None
    is_head_row = [
        _ink_width(row=row) >= HEAD_ROW_MINIMUM_WIDTH_IN_SPACES * line_gap for row in largest_shape
    ]
    head_rows = [row_index for row_index, row_is_head in enumerate(is_head_row) if row_is_head]
    if not head_rows:
        return None
    head_band = RowBand(first_row=head_rows[0], last_row=head_rows[-1])
    is_head_sized = (
        HEAD_MINIMUM_HEIGHT_IN_SPACES * line_gap
        <= head_band.height
        <= HEAD_MAXIMUM_HEIGHT_IN_SPACES * line_gap
    )
    if not is_head_sized:
        return None
    return head_band


def shapes_of(crop: InkMask) -> list[InkMask]:
    """Split the ink into connected shapes (pixels touching at a side)."""
    remaining_ink = crop.copy()
    shapes: list[InkMask] = []
    while remaining_ink.any():
        seed_rows, seed_columns = np.nonzero(remaining_ink)
        shape = np.zeros_like(remaining_ink)
        shape[seed_rows[0], seed_columns[0]] = True
        shape = _grown_within(shape=shape, ink=remaining_ink)
        shapes.append(shape)
        remaining_ink &= ~shape
    return shapes


def _grown_by(*, mask: InkMask, radius: int) -> InkMask:
    """Widen every ink shape by `radius` pixels in each of the four directions, step by step."""
    grown = mask.copy()
    for _ in range(radius):
        step = grown.copy()
        step[1:, :] |= grown[:-1, :]
        step[:-1, :] |= grown[1:, :]
        step[:, 1:] |= grown[:, :-1]
        step[:, :-1] |= grown[:, 1:]
        grown = step
    return grown


def _grown_within(*, shape: InkMask, ink: InkMask) -> InkMask:
    """Grow a shape into touching ink pixels until it stops growing."""
    while True:
        grown = shape.copy()
        grown[1:, :] |= shape[:-1, :]
        grown[:-1, :] |= shape[1:, :]
        grown[:, 1:] |= shape[:, :-1]
        grown[:, :-1] |= shape[:, 1:]
        grown &= ink
        if np.array_equal(grown, shape):
            return shape
        shape = grown


def _ink_width(row: NDArray[np.bool_]) -> int:
    ink_columns = np.flatnonzero(row)
    if ink_columns.size == 0:
        return 0
    return int(ink_columns[-1] - ink_columns[0] + 1)

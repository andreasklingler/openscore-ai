"""Draw simple synthetic pages for image analysis tests: staves, note heads and stems.

Pages are drawn, never taken from real sheets, so no sheet contents end up in the tests.
Positions follow `staff_position`: 0 is the bottom line, 1 the space above, 8 the top line.
"""

import io
from dataclasses import dataclass

import numpy as np
from PIL import Image

from app.imaging.notes.note_heads import (
    PixelBox,
)
from app.imaging.pixels.page_pixels import (
    GrayPixels,
    InkMask,
)

PAPER = 255
PEN = 20
LINE_GAP = 20
LINE_THICKNESS = 2
STEM_LENGTH_IN_SPACES = 3
HEAD_HALF_WIDTH = 13
HEAD_HALF_HEIGHT = 9
RING_THICKNESS = 3
STEM_THICKNESS = 2


@dataclass(frozen=True, slots=True, kw_only=True)
class DrawnStaff:
    """Where a staff was drawn.

    Attributes:
        top_line_y: The height of the top line at the left edge, in pixels.
        slope: How many pixels the lines drop per pixel to the right.
    """

    top_line_y: int
    slope: float = 0.0

    def bottom_line_y_at(self, x: float) -> float:
        return self.top_line_y + 4 * LINE_GAP + self.slope * x

    def y_of_position(self, *, position: float, x: float) -> float:
        return self.bottom_line_y_at(x) - position * LINE_GAP / 2


def blank_page(*, width: int = 1200, height: int = 600) -> GrayPixels:
    return np.full((height, width), PAPER, dtype=np.uint8)


STAFF_LEFT = 40
STAFF_RIGHT = 1160


def draw_staff(*, page: GrayPixels, staff: DrawnStaff) -> None:
    for line_index in range(5):
        for x in range(STAFF_LEFT, STAFF_RIGHT):
            line_y = round(staff.top_line_y + line_index * LINE_GAP + staff.slope * x)
            page[line_y : line_y + LINE_THICKNESS, x] = PEN


@dataclass(frozen=True, slots=True, kw_only=True)
class DrawnNote:
    """A note to draw: a head at a staff position with a stem going up.

    Attributes:
        x: The head's horizontal center, in pixels.
        position: The head's staff position; halves lie between a line and a space.
        is_hollow: A ring (half or whole note) instead of a filled head.
    """

    x: int
    position: float
    is_hollow: bool = False


def draw_note(*, page: GrayPixels, staff: DrawnStaff, note: DrawnNote) -> PixelBox:
    """Draw the note and return its box, as the AI would give it."""
    x = note.x
    position = note.position
    is_hollow = note.is_hollow
    center_y = staff.y_of_position(position=position, x=x)
    rows, columns = np.ogrid[: page.shape[0], : page.shape[1]]
    distance = ((columns - x) / HEAD_HALF_WIDTH) ** 2 + ((rows - center_y) / HEAD_HALF_HEIGHT) ** 2
    inside_head = distance <= 1
    if is_hollow:
        inner_distance = ((columns - x) / (HEAD_HALF_WIDTH - RING_THICKNESS)) ** 2 + (
            (rows - center_y) / (HEAD_HALF_HEIGHT - RING_THICKNESS)
        ) ** 2
        inside_head &= inner_distance > 1
    page[inside_head] = PEN
    stem_x = x + HEAD_HALF_WIDTH - STEM_THICKNESS
    stem_top = round(center_y - STEM_LENGTH_IN_SPACES * LINE_GAP)
    page[stem_top : round(center_y), stem_x : stem_x + STEM_THICKNESS] = PEN
    return PixelBox(
        left=x - HEAD_HALF_WIDTH,
        top=stem_top,
        right=x + HEAD_HALF_WIDTH + 1,
        bottom=round(center_y + HEAD_HALF_HEIGHT) + 1,
    )


def ink_of(page: GrayPixels) -> InkMask:
    return page < PAPER // 2


def png_of(page: GrayPixels) -> bytes:
    buffer = io.BytesIO()
    Image.fromarray(page).save(buffer, format="PNG")
    return buffer.getvalue()


BAR_LINE_THICKNESS = 2


@dataclass(frozen=True, slots=True, kw_only=True)
class DrawnBarLine:
    """A straight bar line from the upper staff's top line to the lower staff's bottom line.

    Attributes:
        x: The line's left column, in pixels.
        upper_staff: The staff it starts at.
        lower_staff: The staff it ends at; the same as the upper one for a single staff.
    """

    x: int
    upper_staff: DrawnStaff
    lower_staff: DrawnStaff


def draw_bar_line(*, page: GrayPixels, bar_line: DrawnBarLine) -> None:
    """Draw the bar line, following the staves' slope at its column."""
    x = bar_line.x
    top = round(bar_line.upper_staff.top_line_y + bar_line.upper_staff.slope * x)
    bottom = round(bar_line.lower_staff.bottom_line_y_at(x)) + LINE_THICKNESS
    page[top:bottom, x : x + BAR_LINE_THICKNESS] = PEN


LEANING_BAR_LINE_THICKNESS = 3


def draw_leaning_bar_line(*, page: GrayPixels, bar_line: DrawnBarLine, drift: int) -> None:
    """Draw a bar line on level staves that drifts `drift` pixels right from top to bottom.

    A hand-drawn line leans like this; it is `LEANING_BAR_LINE_THICKNESS` pixels wide.
    """
    top = bar_line.upper_staff.top_line_y
    bottom = round(bar_line.lower_staff.bottom_line_y_at(bar_line.x)) + LINE_THICKNESS
    for row in range(top, bottom):
        left = bar_line.x + round(drift * (row - top) / (bottom - top))
        page[row, left : left + LEANING_BAR_LINE_THICKNESS] = PEN


BRACE_WIDTH = 24
BRACE_THICKNESS = 3
BRACE_DISTANCES_FROM_TIP = (0.0, 0.12, 0.25, 0.6, 0.85, 1.0)
"""Heights along one arm of a brace: 0 at the tip, 1 at the arm's end."""
BRACE_OFFSETS_FROM_TIP = (0.0, 0.5, 0.6, 0.25, 0.4, 1.0)
"""How far right of the tip the arm lies at those heights, as shares of `BRACE_WIDTH`."""


@dataclass(frozen=True, slots=True, kw_only=True)
class DrawnBrace:
    """A curly brace from the first staff's top line to the last staff's bottom line.

    Attributes:
        tip_x: The column of its tip, its leftmost point; its ends lie `BRACE_WIDTH` further right.
        first_staff: The top staff it joins.
        last_staff: The bottom staff it joins.
        tip_height_share: How far down its height the tip lies; 0.5 is the middle.
    """

    tip_x: int
    first_staff: DrawnStaff
    last_staff: DrawnStaff
    tip_height_share: float = 0.5


def draw_brace(*, page: GrayPixels, brace: DrawnBrace) -> None:
    """Draw the brace: from the tip each arm swings right, bends back and ends furthest right."""
    top = round(brace.first_staff.top_line_y + brace.first_staff.slope * brace.tip_x)
    bottom = round(brace.last_staff.bottom_line_y_at(brace.tip_x))
    tip_row = top + brace.tip_height_share * (bottom - top)
    for row in range(top, bottom + 1):
        arm_height = tip_row - top if row < tip_row else bottom - tip_row
        distance_from_tip = abs(row - tip_row) / arm_height
        offset = np.interp(distance_from_tip, BRACE_DISTANCES_FROM_TIP, BRACE_OFFSETS_FROM_TIP)
        left = brace.tip_x + round(float(offset) * BRACE_WIDTH)
        page[row, left : left + BRACE_THICKNESS] = PEN


@dataclass(frozen=True, slots=True, kw_only=True)
class DrawnWave:
    """How a shaky hand draws a straight line: swinging evenly to both sides.

    Attributes:
        amplitude: How far it swings to each side, in pixels.
        period: The height of one full swing, in pixels.
    """

    amplitude: float
    period: float


WAVY_LINE_THICKNESS = 3


def draw_wavy_line(*, page: GrayPixels, line: DrawnBarLine, wave: DrawnWave) -> None:
    """Draw a line on level staves that swings around its column."""
    top = line.upper_staff.top_line_y
    bottom = round(line.lower_staff.bottom_line_y_at(line.x)) + LINE_THICKNESS
    for row in range(top, bottom):
        swing = wave.amplitude * np.sin(2 * np.pi * (row - top) / wave.period)
        left = line.x + round(float(swing))
        page[row, left : left + WAVY_LINE_THICKNESS] = PEN

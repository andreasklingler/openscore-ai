"""The piece of a page looked at around one note, and the bands of ink in it."""

import itertools
from dataclasses import dataclass
from enum import Enum

from app.imaging.notes.note_heads import PixelBox, RowBand
from app.imaging.pixels.page_pixels import InkMask

SHORT_LINE_STICKS_OUT_IN_SPACES = 0.2
"""A line through a head sticks out this far on both sides of it."""

SHORT_LINE_MAXIMUM_THICKNESS_IN_SPACES = 0.55
"""Wide ink thicker than this is a beam or something else, not a short line."""


class Side(Enum):
    """Which side of the staff."""

    ABOVE = -1
    BELOW = 1


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffLines:
    """The outer lines of a staff where the note is."""

    top_y: float
    bottom_y: float
    line_gap: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """The ink around a note's box, and the box in the window's own coordinates."""

    ink: InkMask
    origin: tuple[int, int]
    box: PixelBox
    line_gap: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Head:
    """A blob of solid ink that may be a note head: its rows and its usual left and right end."""

    rows: RowBand
    left: int
    right: int


def bands_of(is_member: tuple[bool, ...]) -> tuple[RowBand, ...]:
    """The runs of neighbouring members."""
    bands: list[RowBand] = []
    first_row = 0
    for member, rows in itertools.groupby(is_member):
        row_count = sum(1 for _ in rows)
        if member:
            bands.append(RowBand(first_row=first_row, last_row=first_row + row_count - 1))
        first_row += row_count
    return tuple(bands)

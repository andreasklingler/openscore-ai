from dataclasses import dataclass

import pytest

from app.imaging.ledger_lines import OutsideNote, read_outside_note
from app.imaging.note_heads import PixelBox
from app.imaging.page_pixels import GrayPixels
from app.imaging.staff_lines import find_staves
from tests.unit.imaging.synthetic_pages import (
    LINE_GAP,
    PEN,
    DrawnStaff,
    blank_page,
    draw_staff,
    ink_of,
)

STAFF = DrawnStaff(top_line_y=200)
BOTTOM_LINE_Y = 280
TOP_LINE_Y = 200
NOTE_X = 500

# A hand-drawn head is narrower than a staff space; a short line sticks out on both sides.
HEAD_HALF_WIDTH = 8
HEAD_HALF_HEIGHT = 8
SHORT_LINE_HALF_WIDTH = 16
SHORT_LINE_THICKNESS = 4
STEM_LENGTH = 3 * LINE_GAP


@dataclass(frozen=True, slots=True, kw_only=True)
class LowOrHighNote:
    """A note outside the staff, drawn in pixels as a writer might space it.

    Attributes:
        head_y: The height of the head's middle.
        short_line_ys: The heights of its short lines.
        stem_up: Whether the stem goes up; otherwise down.
    """

    head_y: int
    short_line_ys: tuple[int, ...] = ()
    stem_up: bool = False
    head_half_width: int = HEAD_HALF_WIDTH
    short_line_half_width: int = SHORT_LINE_HALF_WIDTH


def draw(*, page: GrayPixels, note: LowOrHighNote) -> PixelBox:
    """Draw the note and return a box around its head and stem, without the short lines."""
    for line_y in note.short_line_ys:
        first_row = line_y - SHORT_LINE_THICKNESS // 2
        page[
            first_row : first_row + SHORT_LINE_THICKNESS,
            NOTE_X - note.short_line_half_width : NOTE_X + note.short_line_half_width,
        ] = PEN
    head_rows = slice(note.head_y - HEAD_HALF_HEIGHT, note.head_y + HEAD_HALF_HEIGHT + 1)
    for row in range(head_rows.start, head_rows.stop):
        share = 1 - ((row - note.head_y) / (HEAD_HALF_HEIGHT + 1)) ** 2
        half_width = round(note.head_half_width * share**0.5)
        page[row, NOTE_X - half_width : NOTE_X + half_width + 1] = PEN
    stem_end = note.head_y - STEM_LENGTH if note.stem_up else note.head_y + STEM_LENGTH
    stem_x = NOTE_X - note.head_half_width
    page[min(stem_end, note.head_y) : max(stem_end, note.head_y), stem_x : stem_x + 2] = PEN
    return PixelBox(
        left=NOTE_X - note.head_half_width - 2,
        top=min(stem_end, note.head_y - HEAD_HALF_HEIGHT),
        right=NOTE_X + note.head_half_width + 2,
        bottom=max(stem_end, note.head_y + HEAD_HALF_HEIGHT),
    )


def read(*, note: LowOrHighNote, staves: tuple[DrawnStaff, ...] = (STAFF,)) -> OutsideNote | None:
    page = blank_page()
    for staff in staves:
        draw_staff(page=page, staff=staff)
    box = draw(page=page, note=note)
    ink = ink_of(page)
    return read_outside_note(ink=ink, staves=find_staves(ink), box=box)


@pytest.mark.parametrize("head_y", [BOTTOM_LINE_Y + 11, BOTTOM_LINE_Y + 15])
def test_head_without_a_short_line_is_just_below_the_staff_however_low_it_hangs(
    head_y: int,
) -> None:
    assert read(note=LowOrHighNote(head_y=head_y)) == OutsideNote(position=-1)


@pytest.mark.parametrize(
    ("note", "position"),
    [
        (LowOrHighNote(head_y=BOTTOM_LINE_Y + 19, short_line_ys=(BOTTOM_LINE_Y + 19,)), -2),
        (LowOrHighNote(head_y=BOTTOM_LINE_Y + 34, short_line_ys=(BOTTOM_LINE_Y + 17,)), -3),
        (
            LowOrHighNote(
                head_y=BOTTOM_LINE_Y + 36,
                short_line_ys=(BOTTOM_LINE_Y + 17, BOTTOM_LINE_Y + 36),
            ),
            -4,
        ),
        (LowOrHighNote(head_y=TOP_LINE_Y - 13, stem_up=True), 9),
        (LowOrHighNote(head_y=TOP_LINE_Y - 19, short_line_ys=(TOP_LINE_Y - 19,)), 10),
    ],
)
def test_short_lines_decide_the_position(note: LowOrHighNote, position: int) -> None:
    assert read(note=note) == OutsideNote(position=position)


def test_note_between_two_staves_is_read_on_the_staff_its_head_is_near() -> None:
    lower_staff = DrawnStaff(top_line_y=400)

    finding = read(note=LowOrHighNote(head_y=BOTTOM_LINE_Y + 14), staves=(STAFF, lower_staff))

    assert finding == OutsideNote(position=-1)


def test_head_far_out_without_a_short_line_has_no_position() -> None:
    assert read(note=LowOrHighNote(head_y=BOTTOM_LINE_Y + 34)) == OutsideNote(position=None)


@pytest.mark.parametrize("head_y", [BOTTOM_LINE_Y, BOTTOM_LINE_Y - 30])
def test_head_on_the_staff_is_left_to_the_other_measurement(head_y: int) -> None:
    assert read(note=LowOrHighNote(head_y=head_y)) is None


@pytest.mark.parametrize("head_half_width", [8, 10, 12])
@pytest.mark.parametrize(
    "placed",
    [
        (12, (), -1),
        (20, (20,), -2),
        (34, (17,), -3),
    ],
)
def test_wide_heads_are_not_taken_for_short_lines(
    head_half_width: int, placed: tuple[int, tuple[int, ...], int]
) -> None:
    head_below, lines_below, position = placed
    note = LowOrHighNote(
        head_y=BOTTOM_LINE_Y + head_below,
        short_line_ys=tuple(BOTTOM_LINE_Y + line_below for line_below in lines_below),
        head_half_width=head_half_width,
        short_line_half_width=head_half_width + 8,
    )

    assert read(note=note) == OutsideNote(position=position)


@pytest.mark.parametrize(
    "head_y",
    [BOTTOM_LINE_Y + offset for offset in (3, 4, 5, 6)]
    + [TOP_LINE_Y - offset for offset in (3, 4, 5, 6)],
)
def test_head_on_an_outer_line_drawn_slightly_off_is_left_to_the_other_measurement(
    head_y: int,
) -> None:
    note = LowOrHighNote(head_y=head_y, stem_up=head_y < BOTTOM_LINE_Y)

    assert read(note=note) is None


def test_ink_below_a_note_on_the_staff_is_not_taken_for_its_head() -> None:
    page = blank_page()
    draw_staff(page=page, staff=STAFF)
    box = draw(page=page, note=LowOrHighNote(head_y=TOP_LINE_Y + 50))
    page[BOTTOM_LINE_Y + 20 : BOTTOM_LINE_Y + 30, NOTE_X - 9 : NOTE_X + 9] = PEN
    taller_box = PixelBox(left=box.left, top=box.top, right=box.right, bottom=BOTTOM_LINE_Y + 32)
    ink = ink_of(page)

    assert read_outside_note(ink=ink, staves=find_staves(ink), box=taller_box) is None


def test_head_a_space_out_with_an_unseen_short_line_has_no_position() -> None:
    assert read(note=LowOrHighNote(head_y=BOTTOM_LINE_Y + 20)) == OutsideNote(position=None)


def test_note_between_two_staves_with_uncountable_lines_has_no_position() -> None:
    lower_staff = DrawnStaff(top_line_y=400)

    finding = read(note=LowOrHighNote(head_y=BOTTOM_LINE_Y + 34), staves=(STAFF, lower_staff))

    assert finding == OutsideNote(position=None)

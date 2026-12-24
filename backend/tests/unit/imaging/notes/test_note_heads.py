import pytest

from app.imaging.notes.note_heads import (
    PixelBox,
    measured_staff_position,
    staff_of_box,
)
from app.imaging.pixels.staff_lines import (
    find_staves,
)
from tests.unit.imaging.synthetic_pages import (
    DrawnNote,
    DrawnStaff,
    blank_page,
    draw_note,
    draw_staff,
    ink_of,
)

STAFF = DrawnStaff(top_line_y=200)


@pytest.mark.parametrize("position", [-3, -2, -1, 0, 1, 2, 4, 7, 8, 9])
@pytest.mark.parametrize("head", ["filled", "hollow"])
def test_head_on_a_line_or_in_a_space_is_measured_at_its_position(position: int, head: str) -> None:
    page = blank_page()
    draw_staff(page=page, staff=STAFF)
    note = DrawnNote(x=500, position=position, is_hollow=head == "hollow")
    box = draw_note(page=page, staff=STAFF, note=note)
    ink = ink_of(page)
    (staff,) = find_staves(ink)

    measured = measured_staff_position(ink=ink, staff=staff, box=box)

    assert measured == pytest.approx(position, abs=0.25)


def test_head_between_a_line_and_a_space_measures_in_between() -> None:
    page = blank_page()
    draw_staff(page=page, staff=STAFF)
    box = draw_note(page=page, staff=STAFF, note=DrawnNote(x=500, position=-0.5, is_hollow=True))
    ink = ink_of(page)
    (staff,) = find_staves(ink)

    measured = measured_staff_position(ink=ink, staff=staff, box=box)

    assert measured == pytest.approx(-0.5, abs=0.25)


def test_empty_box_has_no_head() -> None:
    page = blank_page()
    draw_staff(page=page, staff=STAFF)
    ink = ink_of(page)
    (staff,) = find_staves(ink)
    empty_box = PixelBox(left=480, top=150, right=520, bottom=290)

    assert measured_staff_position(ink=ink, staff=staff, box=empty_box) is None


def test_box_with_two_heads_is_not_measured() -> None:
    page = blank_page()
    draw_staff(page=page, staff=STAFF)
    first_box = draw_note(page=page, staff=STAFF, note=DrawnNote(x=500, position=1))
    second_box = draw_note(page=page, staff=STAFF, note=DrawnNote(x=535, position=5))
    ink = ink_of(page)
    (staff,) = find_staves(ink)
    box_around_both = PixelBox(
        left=first_box.left,
        top=min(first_box.top, second_box.top),
        right=second_box.right,
        bottom=max(first_box.bottom, second_box.bottom),
    )

    assert measured_staff_position(ink=ink, staff=staff, box=box_around_both) is None


def test_box_belongs_to_the_nearest_staff() -> None:
    page = blank_page()
    lower_staff = DrawnStaff(top_line_y=420)
    draw_staff(page=page, staff=STAFF)
    draw_staff(page=page, staff=lower_staff)
    box = draw_note(page=page, staff=lower_staff, note=DrawnNote(x=500, position=3))
    staves = find_staves(ink_of(page))

    assert staff_of_box(staves=staves, box=box) == staves[1]


def test_box_far_from_every_staff_has_no_staff() -> None:
    page = blank_page()
    draw_staff(page=page, staff=STAFF)
    staves = find_staves(ink_of(page))
    box_in_the_title = PixelBox(left=100, top=5, right=140, bottom=30)

    assert staff_of_box(staves=staves, box=box_in_the_title) is None


def test_box_between_two_close_staves_has_no_staff() -> None:
    page = blank_page()
    lower_staff = DrawnStaff(top_line_y=360)
    draw_staff(page=page, staff=STAFF)
    draw_staff(page=page, staff=lower_staff)
    staves = find_staves(ink_of(page))
    box_between = PixelBox(left=480, top=300, right=520, bottom=340)

    assert staff_of_box(staves=staves, box=box_between) is None

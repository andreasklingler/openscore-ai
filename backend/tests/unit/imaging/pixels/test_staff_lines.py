import pytest

from app.imaging.pixels.staff_lines import (
    find_staves,
)
from tests.unit.imaging.synthetic_pages import (
    LINE_GAP,
    PEN,
    DrawnStaff,
    blank_page,
    draw_staff,
    ink_of,
)


def test_two_staves_are_found_top_to_bottom() -> None:
    page = blank_page()
    upper_staff = DrawnStaff(top_line_y=100)
    lower_staff = DrawnStaff(top_line_y=350)
    draw_staff(page=page, staff=upper_staff)
    draw_staff(page=page, staff=lower_staff)

    staves = find_staves(ink_of(page))

    assert len(staves) == 2
    assert staves[0].bottom_line_y_at(600) == pytest.approx(
        upper_staff.bottom_line_y_at(600), abs=1
    )
    assert staves[1].bottom_line_y_at(600) == pytest.approx(
        lower_staff.bottom_line_y_at(600), abs=1
    )
    assert staves[0].line_gap_at(600) == pytest.approx(LINE_GAP, abs=0.5)


def test_slanted_staff_lines_are_followed_across_the_page() -> None:
    page = blank_page()
    slanted_staff = DrawnStaff(top_line_y=150, slope=0.04)
    draw_staff(page=page, staff=slanted_staff)

    (staff,) = find_staves(ink_of(page))

    for x in (100, 600, 1100):
        assert staff.bottom_line_y_at(x) == pytest.approx(slanted_staff.bottom_line_y_at(x), abs=2)


def test_a_beam_between_the_lines_does_not_hide_the_staff() -> None:
    page = blank_page()
    draw_staff(page=page, staff=DrawnStaff(top_line_y=100))
    page[128:133, 40:1160] = PEN

    staves = find_staves(ink_of(page))

    assert len(staves) == 1


def test_beam_one_space_above_the_staff_is_not_taken_for_its_top_line() -> None:
    page = blank_page()
    staff = DrawnStaff(top_line_y=200)
    draw_staff(page=page, staff=staff)
    page[178:183, 40:1160] = PEN

    (found_staff,) = find_staves(ink_of(page))

    assert found_staff.line_ys_at(600)[0] == pytest.approx(201, abs=1)

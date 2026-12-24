import pytest

from app.imaging.pixels.staff_lines import (
    Staff,
    find_staves,
    staff_without_stray_strips,
    staves_from_line_rows,
    usual_line_gap,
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


def test_strip_where_a_stroke_shifts_the_staff_is_left_out() -> None:
    page = blank_page()
    staff = DrawnStaff(top_line_y=200)
    draw_staff(page=page, staff=staff)
    page[180:182, 40:300] = PEN

    (found_staff,) = find_staves(ink_of(page))

    for x in (100, 600, 1100):
        assert found_staff.line_ys_at(x)[0] == pytest.approx(201, abs=1)


def test_staff_whose_strips_all_disagree_is_left_out() -> None:
    bottom_line_ys = (100.0, 200.0, 100.0, 200.0)
    line_ys = tuple(
        tuple(bottom - gap * 12.0 for gap in (4, 3, 2, 1, 0)) for bottom in bottom_line_ys
    )
    staff = Staff(sample_xs=(0.0, 100.0, 200.0, 300.0), line_ys=line_ys)

    assert staff_without_stray_strips(staff) is None


def test_staff_needs_five_lines_per_sample() -> None:
    with pytest.raises(ValueError, match="five lines"):
        Staff(sample_xs=(10.0,), line_ys=((1.0, 2.0, 3.0),))
    with pytest.raises(ValueError, match="one set of line heights per sample"):
        Staff(sample_xs=(), line_ys=())


def test_page_without_staves_has_none() -> None:
    assert find_staves(ink_of(blank_page())) == ()


def test_rows_with_extra_lines_still_group_into_staves() -> None:
    rows = [100.0, 120.0, 130.0, 140.0, 160.0, 180.0, 300.0, 320.0, 340.0, 360.0, 380.0]

    staves = staves_from_line_rows(rows)

    assert staves == [(100.0, 120.0, 140.0, 160.0, 180.0), (300.0, 320.0, 340.0, 360.0, 380.0)]


def test_usual_line_gap_ignores_rare_gaps() -> None:
    assert usual_line_gap([100.0, 120.0, 140.0, 160.0, 180.0, 400.0]) == pytest.approx(20.0)
    assert usual_line_gap([100.0]) is None

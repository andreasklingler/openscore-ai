import pytest

from app.imaging.layout.page_layout import (
    StaffExtent,
    StaffGap,
    new_system_flags_from_gaps,
    page_layout_from_staves,
    staff_extent,
)
from app.imaging.pixels.staff_lines import find_staves
from tests.unit.imaging.synthetic_pages import (
    LINE_GAP,
    PEN,
    STAFF_LEFT,
    STAFF_RIGHT,
    DrawnBarLine,
    DrawnStaff,
    blank_page,
    draw_bar_line,
    draw_leaning_bar_line,
    draw_staff,
    ink_of,
)

PAGE_WIDTH = 1200
PAGE_HEIGHT = 1400


def _layout_of_staves_at(
    *, top_line_ys: list[int], bar_lines_between: list[int]
) -> tuple[int, ...]:
    """Draw staves at the given heights, join the given neighbours (by upper index) with a bar
    line at both ends, and return the staff count of each system found."""
    page = blank_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    drawn_staves = [DrawnStaff(top_line_y=top_line_y) for top_line_y in top_line_ys]
    for drawn_staff in drawn_staves:
        draw_staff(page=page, staff=drawn_staff)
    for upper_index in bar_lines_between:
        for x in (STAFF_LEFT, STAFF_RIGHT - 2):
            bar_line = DrawnBarLine(
                x=x,
                upper_staff=drawn_staves[upper_index],
                lower_staff=drawn_staves[upper_index + 1],
            )
            draw_bar_line(page=page, bar_line=bar_line)
    ink = ink_of(page)
    layout = page_layout_from_staves(ink=ink, staves=find_staves(ink))
    return layout.staff_counts


def test_evenly_spaced_staves_without_bar_lines_are_one_system_each() -> None:
    top_line_ys = [100, 300, 500, 700]

    staff_counts = _layout_of_staves_at(top_line_ys=top_line_ys, bar_lines_between=[])

    assert staff_counts == (1, 1, 1, 1)


def test_wider_gaps_separate_systems_of_unjoined_staves() -> None:
    top_line_ys = [100, 260, 540, 700]

    staff_counts = _layout_of_staves_at(top_line_ys=top_line_ys, bar_lines_between=[])

    assert staff_counts == (2, 2)


def test_bar_lines_group_evenly_spaced_staves_into_systems() -> None:
    top_line_ys = [100, 300, 500, 700]

    staff_counts = _layout_of_staves_at(top_line_ys=top_line_ys, bar_lines_between=[0, 2])

    assert staff_counts == (2, 2)


def test_staff_box_runs_from_the_staff_ends_and_lines_relative_to_the_page() -> None:
    page = blank_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    drawn_staff = DrawnStaff(top_line_y=200)
    draw_staff(page=page, staff=drawn_staff)
    ink = ink_of(page)

    layout = page_layout_from_staves(ink=ink, staves=find_staves(ink))

    box = layout.systems[0].staves[0].box
    assert box.x0 == pytest.approx(STAFF_LEFT / PAGE_WIDTH, abs=0.002)
    assert box.x1 == pytest.approx(STAFF_RIGHT / PAGE_WIDTH, abs=0.002)
    assert box.y0 == pytest.approx(200 / PAGE_HEIGHT, abs=0.002)
    assert box.y1 == pytest.approx((200 + 4 * LINE_GAP) / PAGE_HEIGHT, abs=0.002)


def test_slanted_staves_keep_their_gap_and_bar_line() -> None:
    page = blank_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    upper_staff = DrawnStaff(top_line_y=100, slope=0.03)
    lower_staff = DrawnStaff(top_line_y=260, slope=0.03)
    draw_staff(page=page, staff=upper_staff)
    draw_staff(page=page, staff=lower_staff)
    bar_line = DrawnBarLine(x=STAFF_LEFT, upper_staff=upper_staff, lower_staff=lower_staff)
    draw_bar_line(page=page, bar_line=bar_line)
    ink = ink_of(page)

    layout = page_layout_from_staves(ink=ink, staves=find_staves(ink))

    assert layout.staff_counts == (2,)


def test_a_stem_reaching_into_the_gap_does_not_join_staves() -> None:
    page = blank_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    upper_staff = DrawnStaff(top_line_y=100)
    lower_staff = DrawnStaff(top_line_y=300)
    draw_staff(page=page, staff=upper_staff)
    draw_staff(page=page, staff=lower_staff)
    stem_top = round(upper_staff.bottom_line_y_at(600))
    page[stem_top : stem_top + 3 * LINE_GAP, 600:602] = PEN
    ink = ink_of(page)

    layout = page_layout_from_staves(ink=ink, staves=find_staves(ink))

    assert layout.staff_counts == (1, 1)


def test_a_wide_gap_starts_a_new_system() -> None:
    gaps = [
        StaffGap(height_in_spaces=4, is_joined_by_stroke=False),
        StaffGap(height_in_spaces=8, is_joined_by_stroke=False),
        StaffGap(height_in_spaces=4, is_joined_by_stroke=False),
    ]

    assert new_system_flags_from_gaps(gaps) == (False, True, False)


def test_a_joining_stroke_keeps_staves_together_across_a_wide_gap() -> None:
    gaps = [
        StaffGap(height_in_spaces=4, is_joined_by_stroke=False),
        StaffGap(height_in_spaces=10, is_joined_by_stroke=True),
        StaffGap(height_in_spaces=4, is_joined_by_stroke=False),
    ]

    assert new_system_flags_from_gaps(gaps) == (False, False, False)


def test_staff_lines_with_a_short_break_stay_one_staff() -> None:
    page = blank_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    draw_staff(page=page, staff=DrawnStaff(top_line_y=200))
    page[190:290, 500:530] = 255
    ink = ink_of(page)

    (staff,) = find_staves(ink)
    extent = staff_extent(ink=ink, staff=staff)

    assert extent == StaffExtent(left=STAFF_LEFT, right=STAFF_RIGHT - 1)


def test_a_leaning_hand_drawn_bar_line_joins_staves() -> None:
    page = blank_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    upper_staff = DrawnStaff(top_line_y=100)
    lower_staff = DrawnStaff(top_line_y=300)
    draw_staff(page=page, staff=upper_staff)
    draw_staff(page=page, staff=lower_staff)
    stroke = DrawnBarLine(x=600, upper_staff=upper_staff, lower_staff=lower_staff)
    draw_leaning_bar_line(page=page, bar_line=stroke, drift=10)
    ink = ink_of(page)

    layout = page_layout_from_staves(ink=ink, staves=find_staves(ink))

    assert layout.staff_counts == (2,)

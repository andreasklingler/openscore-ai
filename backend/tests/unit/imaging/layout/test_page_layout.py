import pytest

from app.imaging.layout.page_layout import (
    PlacedStaff,
    StaffExtent,
    StaffGap,
    new_system_flags_from_gaps,
    page_layout_from_staves,
    staff_extent,
    staff_gap,
)
from app.imaging.pixels.staff_lines import (
    LINES_PER_STAFF,
    Staff,
    find_staves,
)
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
NARROW_GAP_STAFF_DISTANCE = 160
"""Top line to top line: a staff is 80 pixels high, so this leaves a 4-space gap."""
WIDE_GAP_STAFF_DISTANCE = 280
"""Top line to top line: leaves a 10-space gap."""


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


def test_bar_lines_through_every_gap_make_one_system() -> None:
    top_line_ys = [100, 300, 500, 700]

    staff_counts = _layout_of_staves_at(top_line_ys=top_line_ys, bar_lines_between=[0, 1, 2])

    assert staff_counts == (4,)


def test_a_bar_line_joins_staves_across_a_wide_gap() -> None:
    top_line_ys = [100, 260, 540, 700]

    staff_counts = _layout_of_staves_at(top_line_ys=top_line_ys, bar_lines_between=[0, 1, 2])

    assert staff_counts == (4,)


def test_a_page_without_staves_has_no_systems() -> None:
    page = blank_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)

    layout = page_layout_from_staves(ink=ink_of(page), staves=())

    assert layout.systems == ()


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


def test_a_label_over_three_lines_left_of_the_staff_does_not_widen_its_box() -> None:
    page = blank_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    draw_staff(page=page, staff=DrawnStaff(top_line_y=200))
    page[205:265, 5:25] = PEN
    ink = ink_of(page)

    layout = page_layout_from_staves(ink=ink, staves=find_staves(ink))

    box = layout.systems[0].staves[0].box
    assert box.x0 == pytest.approx(STAFF_LEFT / PAGE_WIDTH, abs=0.002)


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


def test_uneven_gaps_of_a_melody_page_keep_one_staff_per_system() -> None:
    gaps = [
        StaffGap(height_in_spaces=4, is_joined_by_stroke=False),
        StaffGap(height_in_spaces=6.5, is_joined_by_stroke=False),
        StaffGap(height_in_spaces=5, is_joined_by_stroke=False),
    ]

    assert new_system_flags_from_gaps(gaps) == (True, True, True)


def test_wide_gaps_that_give_unequal_systems_leave_the_strokes_to_decide() -> None:
    gaps = [
        StaffGap(height_in_spaces=4, is_joined_by_stroke=False),
        StaffGap(height_in_spaces=10, is_joined_by_stroke=False),
        StaffGap(height_in_spaces=4, is_joined_by_stroke=False),
        StaffGap(height_in_spaces=4, is_joined_by_stroke=False),
    ]

    assert new_system_flags_from_gaps(gaps) == (True, True, True, True)


def test_overlapping_staves_do_not_make_every_gap_wide() -> None:
    gaps = [
        StaffGap(height_in_spaces=-0.5, is_joined_by_stroke=False),
        StaffGap(height_in_spaces=4, is_joined_by_stroke=True),
        StaffGap(height_in_spaces=4, is_joined_by_stroke=True),
    ]

    assert new_system_flags_from_gaps(gaps) == (True, False, False)


def test_only_overlapping_staves_leave_the_strokes_to_decide() -> None:
    gaps = [StaffGap(height_in_spaces=-0.5, is_joined_by_stroke=True)]

    assert new_system_flags_from_gaps(gaps) == (False,)


def test_even_gaps_follow_the_joining_strokes() -> None:
    gaps = [
        StaffGap(height_in_spaces=5, is_joined_by_stroke=True),
        StaffGap(height_in_spaces=5.5, is_joined_by_stroke=False),
        StaffGap(height_in_spaces=5, is_joined_by_stroke=True),
    ]

    assert new_system_flags_from_gaps(gaps) == (False, True, False)


def test_a_single_staff_has_no_gaps_to_decide() -> None:
    assert new_system_flags_from_gaps([]) == ()


def _staff_sampled_at(*, drawn_staff: DrawnStaff, sample_xs: tuple[float, ...]) -> Staff:
    """The staff as `find_staves` would report it from strips centered at `sample_xs`."""
    line_ys = tuple(
        tuple(
            drawn_staff.top_line_y + line_index * LINE_GAP + drawn_staff.slope * x
            for line_index in range(LINES_PER_STAFF)
        )
        for x in sample_xs
    )
    return Staff(sample_xs=sample_xs, line_ys=line_ys)


def test_slanted_staff_extent_reaches_beyond_its_samples() -> None:
    page = blank_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    drawn_staff = DrawnStaff(top_line_y=200, slope=0.02)
    draw_staff(page=page, staff=drawn_staff)
    staff = _staff_sampled_at(drawn_staff=drawn_staff, sample_xs=(350, 600, 850))

    extent = staff_extent(ink=ink_of(page), staff=staff)

    assert extent.left == pytest.approx(STAFF_LEFT, abs=2)
    assert extent.right == pytest.approx(STAFF_RIGHT - 1, abs=2)


def test_staff_lines_with_a_short_break_stay_one_staff() -> None:
    page = blank_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    draw_staff(page=page, staff=DrawnStaff(top_line_y=200))
    page[190:290, 500:530] = 255
    ink = ink_of(page)

    (staff,) = find_staves(ink)
    extent = staff_extent(ink=ink, staff=staff)

    assert extent == StaffExtent(left=STAFF_LEFT, right=STAFF_RIGHT - 1)


def test_staff_lines_with_a_long_break_keep_the_longer_piece() -> None:
    page = blank_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    draw_staff(page=page, staff=DrawnStaff(top_line_y=200))
    page[190:290, 300:400] = 255
    ink = ink_of(page)

    (staff,) = find_staves(ink)
    extent = staff_extent(ink=ink, staff=staff)

    assert extent == StaffExtent(left=400, right=STAFF_RIGHT - 1)


def test_staff_extent_falls_back_to_its_samples_where_no_lines_are_drawn() -> None:
    page = blank_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    staff = _staff_sampled_at(drawn_staff=DrawnStaff(top_line_y=200), sample_xs=(350, 850))

    extent = staff_extent(ink=ink_of(page), staff=staff)

    assert extent == StaffExtent(left=350, right=850)


def test_overlapping_staves_have_a_negative_gap_and_no_joining_stroke() -> None:
    page = blank_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    extent = StaffExtent(left=STAFF_LEFT, right=STAFF_RIGHT - 1)
    upper = PlacedStaff(
        staff=_staff_sampled_at(drawn_staff=DrawnStaff(top_line_y=200), sample_xs=(600,)),
        extent=extent,
    )
    lower = PlacedStaff(
        staff=_staff_sampled_at(drawn_staff=DrawnStaff(top_line_y=240), sample_xs=(600,)),
        extent=extent,
    )

    gap = staff_gap(ink=ink_of(page), upper=upper, lower=lower)

    assert gap.height_in_spaces < 0
    assert not gap.is_joined_by_stroke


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


def test_staff_lines_with_a_break_of_two_spaces_are_split() -> None:
    page = blank_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    draw_staff(page=page, staff=DrawnStaff(top_line_y=200))
    page[190:290, 300 : 300 + 2 * LINE_GAP] = 255
    ink = ink_of(page)

    (staff,) = find_staves(ink)
    extent = staff_extent(ink=ink, staff=staff)

    assert extent == StaffExtent(left=300 + 2 * LINE_GAP, right=STAFF_RIGHT - 1)

import pytest

from app.domain.sheet.layout import (
    PageLayout,
    StaffLayout,
)
from app.imaging.layout.page_layout import (
    page_layout_from_staves,
)
from app.imaging.pixels.page_pixels import (
    GrayPixels,
)
from app.imaging.pixels.staff_lines import (
    find_staves,
)
from tests.unit.imaging.synthetic_pages import (
    BAR_LINE_THICKNESS,
    HEAD_HALF_WIDTH,
    LINE_GAP,
    PEN,
    STAFF_LEFT,
    STAFF_RIGHT,
    STEM_THICKNESS,
    DrawnBarLine,
    DrawnNote,
    DrawnStaff,
    blank_page,
    draw_bar_line,
    draw_leaning_bar_line,
    draw_note,
    draw_staff,
    ink_of,
)

PAGE_WIDTH = 1200
PAGE_HEIGHT = 600
STAFF = DrawnStaff(top_line_y=200)
CLOSING_BAR_LINE_X = STAFF_RIGHT - BAR_LINE_THICKNESS
"""The closing bar line's left column: it ends where the staff lines end."""


def _page_with_staff(staff: DrawnStaff = STAFF) -> GrayPixels:
    page = blank_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    draw_staff(page=page, staff=staff)
    return page


def _draw_bar_lines_at(*, page: GrayPixels, xs: list[int], staff: DrawnStaff = STAFF) -> None:
    for x in xs:
        draw_bar_line(page=page, bar_line=DrawnBarLine(x=x, upper_staff=staff, lower_staff=staff))


def _draw_system_bar_lines_at(*, page: GrayPixels, xs: list[int], staves: list[DrawnStaff]) -> None:
    """Draw bar lines from the top staff's top line to the bottom staff's bottom line."""
    for x in xs:
        bar_line = DrawnBarLine(x=x, upper_staff=staves[0], lower_staff=staves[-1])
        draw_bar_line(page=page, bar_line=bar_line)


def _page_with_staves(staves: list[DrawnStaff]) -> GrayPixels:
    page = blank_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    for staff in staves:
        draw_staff(page=page, staff=staff)
    return page


def _joined_flags(staff: StaffLayout) -> list[bool]:
    return [bar_line.is_joined_to_staff_below for bar_line in staff.bar_lines]


def _layout_of(page: GrayPixels) -> PageLayout:
    ink = ink_of(page)
    return page_layout_from_staves(ink=ink, staves=find_staves(ink))


def _only_staff(page: GrayPixels) -> StaffLayout:
    layout = _layout_of(page)
    assert layout.staff_counts == (1,)
    return layout.systems[0].staves[0]


def _bar_line_lefts_in_pixels(staff: StaffLayout) -> list[int]:
    return [round(bar_line.box.x0 * PAGE_WIDTH) for bar_line in staff.bar_lines]


def test_bar_lines_and_a_closing_bar_line_mark_off_the_measures() -> None:
    page = _page_with_staff()
    _draw_bar_lines_at(page=page, xs=[300, 600, 900, CLOSING_BAR_LINE_X])

    staff = _only_staff(page)

    assert _bar_line_lefts_in_pixels(staff) == [300, 600, 900, CLOSING_BAR_LINE_X]
    assert staff.ends_with_bar_line
    assert staff.measure_count == 4


def test_music_after_the_last_bar_line_is_one_more_measure() -> None:
    page = _page_with_staff()
    _draw_bar_lines_at(page=page, xs=[400, 800])
    draw_note(page=page, staff=STAFF, note=DrawnNote(x=1000, position=3))

    staff = _only_staff(page)

    assert not staff.ends_with_bar_line
    assert staff.measure_count == 3


def test_an_empty_stretch_of_staff_after_the_last_bar_line_is_no_measure() -> None:
    page = _page_with_staff()
    _draw_bar_lines_at(page=page, xs=[400, 800])
    draw_note(page=page, staff=STAFF, note=DrawnNote(x=600, position=3))

    staff = _only_staff(page)

    assert staff.ends_with_bar_line
    assert staff.measure_count == 2


def test_the_line_opening_the_staff_ends_no_measure() -> None:
    page = _page_with_staff()
    _draw_bar_lines_at(page=page, xs=[STAFF_LEFT, 600, CLOSING_BAR_LINE_X])

    staff = _only_staff(page)

    assert _bar_line_lefts_in_pixels(staff) == [600, CLOSING_BAR_LINE_X]
    assert staff.measure_count == 2


def test_a_double_bar_line_is_one_bar_line() -> None:
    page = _page_with_staff()
    _draw_bar_lines_at(page=page, xs=[600, 614])

    staff = _only_staff(page)

    assert len(staff.bar_lines) == 1
    box = staff.bar_lines[0].box
    assert round(box.x0 * PAGE_WIDTH) == 600
    assert round(box.x1 * PAGE_WIDTH) == 614 + BAR_LINE_THICKNESS


def test_bar_line_box_runs_from_the_top_to_the_bottom_line() -> None:
    page = _page_with_staff()
    _draw_bar_lines_at(page=page, xs=[600])

    box = _only_staff(page).bar_lines[0].box

    assert box.y0 == pytest.approx(STAFF.top_line_y / PAGE_HEIGHT, abs=0.004)
    assert box.y1 == pytest.approx(STAFF.bottom_line_y_at(600) / PAGE_HEIGHT, abs=0.004)


def test_a_stem_reaching_out_of_the_staff_is_no_bar_line() -> None:
    page = _page_with_staff()
    stem_bottom = round(STAFF.bottom_line_y_at(600))
    page[STAFF.top_line_y - 3 * LINE_GAP : stem_bottom, 600 : 600 + STEM_THICKNESS] = PEN

    staff = _only_staff(page)

    assert staff.bar_lines == ()


def test_a_stem_reaching_out_below_the_staff_is_no_bar_line() -> None:
    page = _page_with_staff()
    stem_bottom = round(STAFF.bottom_line_y_at(600)) + 3 * LINE_GAP
    page[STAFF.top_line_y : stem_bottom, 600 : 600 + STEM_THICKNESS] = PEN

    staff = _only_staff(page)

    assert staff.bar_lines == ()


def test_a_long_stem_with_a_note_head_on_it_is_no_bar_line() -> None:
    page = _page_with_staff()
    draw_note(page=page, staff=STAFF, note=DrawnNote(x=600, position=0))
    stem_x = 600 + HEAD_HALF_WIDTH - STEM_THICKNESS
    page[
        STAFF.top_line_y : round(STAFF.bottom_line_y_at(600)), stem_x : stem_x + STEM_THICKNESS
    ] = PEN

    staff = _only_staff(page)

    assert staff.bar_lines == ()


def test_a_leaning_hand_drawn_bar_line_is_found() -> None:
    page = _page_with_staff()
    bar_line = DrawnBarLine(x=600, upper_staff=STAFF, lower_staff=STAFF)
    draw_leaning_bar_line(page=page, bar_line=bar_line, drift=4)

    staff = _only_staff(page)

    assert len(staff.bar_lines) == 1


def test_bar_lines_on_a_slanted_staff_are_found() -> None:
    slanted_staff = DrawnStaff(top_line_y=150, slope=0.03)
    page = _page_with_staff(slanted_staff)
    _draw_bar_lines_at(page=page, xs=[400, 800], staff=slanted_staff)

    staff = _only_staff(page)

    assert _bar_line_lefts_in_pixels(staff) == [400, 800]


def test_bar_lines_drawn_across_a_system_join_its_staves() -> None:
    staves = [DrawnStaff(top_line_y=100), DrawnStaff(top_line_y=260)]
    page = _page_with_staves(staves)
    _draw_system_bar_lines_at(page=page, xs=[STAFF_LEFT, 600, CLOSING_BAR_LINE_X], staves=staves)

    layout = _layout_of(page)

    upper, lower = layout.systems[0].staves
    assert _joined_flags(upper) == [True, True]
    assert _joined_flags(lower) == [False, False]
    assert upper.measure_count == lower.measure_count == 2


def test_the_middle_staff_of_a_system_joins_the_staff_below() -> None:
    staves = [DrawnStaff(top_line_y=60), DrawnStaff(top_line_y=220), DrawnStaff(top_line_y=380)]
    page = _page_with_staves(staves)
    _draw_system_bar_lines_at(page=page, xs=[STAFF_LEFT, 600], staves=staves)

    layout = _layout_of(page)

    top, middle, bottom = layout.systems[0].staves
    assert (_joined_flags(top), _joined_flags(middle), _joined_flags(bottom)) == (
        [True],
        [True],
        [False],
    )


def test_bar_lines_drawn_per_staff_do_not_join_staves() -> None:
    staves = [DrawnStaff(top_line_y=100), DrawnStaff(top_line_y=260)]
    page = _page_with_staves(staves)
    _draw_system_bar_lines_at(page=page, xs=[STAFF_LEFT], staves=staves)
    _draw_bar_lines_at(page=page, xs=[600], staff=staves[0])
    _draw_bar_lines_at(page=page, xs=[600], staff=staves[1])

    layout = _layout_of(page)

    upper, lower = layout.systems[0].staves
    assert _joined_flags(upper) == [False]
    assert len(lower.bar_lines) == 1


def test_a_staff_without_bar_lines_is_one_measure() -> None:
    page = _page_with_staff()

    staff = _only_staff(page)

    assert staff.bar_lines == ()
    assert not staff.ends_with_bar_line
    assert staff.measure_count == 1


def test_a_whole_rest_after_the_last_bar_line_is_one_more_measure() -> None:
    page = _page_with_staff()
    _draw_bar_lines_at(page=page, xs=[400, 800])
    second_line_y = STAFF.top_line_y + LINE_GAP
    page[second_line_y : second_line_y + LINE_GAP // 2, 950 : 950 + LINE_GAP] = PEN

    staff = _only_staff(page)

    assert not staff.ends_with_bar_line
    assert staff.measure_count == 3

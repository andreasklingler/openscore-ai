from dataclasses import dataclass

import pytest

from app.domain.sheet.layout import (
    BraceGroup,
)
from app.imaging.layout.braces import (
    find_brace_groups,
)
from app.imaging.layout.page_layout import (
    staff_extent,
)
from app.imaging.pixels.page_pixels import (
    GrayPixels,
)
from app.imaging.pixels.staff_geometry import (
    PlacedStaff,
)
from app.imaging.pixels.staff_lines import (
    find_staves,
)
from tests.unit.imaging.synthetic_pages import (
    LINE_GAP,
    PEN,
    STAFF_LEFT,
    STAFF_RIGHT,
    DrawnBarLine,
    DrawnBrace,
    DrawnStaff,
    DrawnWave,
    blank_page,
    draw_bar_line,
    draw_brace,
    draw_leaning_bar_line,
    draw_staff,
    draw_wavy_line,
    ink_of,
)

STAFF_DISTANCE = 180
"""Top line to top line: leaves a gap of 5 staff spaces."""
FIRST_TOP_LINE_Y = 100
TIP_X = 8
"""The brace's ends reach column 34, clear of the opening line at column 40."""
BRACKET_LEFT = STAFF_LEFT - 12
BRACKET_THICKNESS = 6


@dataclass(frozen=True, slots=True, kw_only=True)
class _DrawnSystem:
    """A page with the staves of one system drawn on it, top to bottom."""

    page: GrayPixels
    staves: tuple[DrawnStaff, ...]

    def draw_opening_line(self) -> None:
        opening_line = DrawnBarLine(
            x=STAFF_LEFT, upper_staff=self.staves[0], lower_staff=self.staves[-1]
        )
        draw_bar_line(page=self.page, bar_line=opening_line)

    def draw_brace_around(self, *, first_staff_number: int, last_staff_number: int) -> None:
        brace = DrawnBrace(
            tip_x=TIP_X,
            first_staff=self.staves[first_staff_number - 1],
            last_staff=self.staves[last_staff_number - 1],
        )
        draw_brace(page=self.page, brace=brace)

    def draw_bracket_around(self, *, first_staff_number: int, last_staff_number: int) -> None:
        """Draw a square choir bracket: a thick straight stroke with a hook at each end."""
        top = self.staves[first_staff_number - 1].top_line_y
        bottom = self.staves[last_staff_number - 1].top_line_y + 4 * LINE_GAP
        self.page[top:bottom, BRACKET_LEFT : BRACKET_LEFT + BRACKET_THICKNESS] = PEN
        self.page[top - 4 : top, BRACKET_LEFT:STAFF_LEFT] = PEN
        self.page[bottom : bottom + 4, BRACKET_LEFT:STAFF_LEFT] = PEN

    def thicken_staff_lines(self, *, line_thickness: int) -> None:
        for staff in self.staves:
            for line_y in range(staff.top_line_y, staff.top_line_y + 5 * LINE_GAP, LINE_GAP):
                self.page[line_y : line_y + line_thickness, STAFF_LEFT:STAFF_RIGHT] = PEN

    def brace_groups(self) -> list[tuple[int, int]]:
        """Find the brace groups, as the numbers of their first and last staff."""
        ink = ink_of(self.page)
        placed_staves = [
            PlacedStaff(staff=staff, extent=staff_extent(ink=ink, staff=staff))
            for staff in find_staves(ink)
        ]
        assert len(placed_staves) == len(self.staves)
        brace_groups = find_brace_groups(ink=ink, placed_staves=placed_staves)
        return [(group.first_staff_number, group.last_staff_number) for group in brace_groups]


def _system_of(*, staff_count: int, slope: float = 0.0) -> _DrawnSystem:
    page = blank_page(height=200 + staff_count * STAFF_DISTANCE)
    staves = tuple(
        DrawnStaff(top_line_y=FIRST_TOP_LINE_Y + staff_index * STAFF_DISTANCE, slope=slope)
        for staff_index in range(staff_count)
    )
    for staff in staves:
        draw_staff(page=page, staff=staff)
    return _DrawnSystem(page=page, staves=staves)


def test_a_brace_beside_the_opening_line_joins_the_piano_staves() -> None:
    system = _system_of(staff_count=2)
    system.draw_opening_line()
    system.draw_brace_around(first_staff_number=1, last_staff_number=2)

    assert system.brace_groups() == [(1, 2)]


def test_a_brace_without_an_opening_line_joins_its_staves() -> None:
    system = _system_of(staff_count=2)
    system.draw_brace_around(first_staff_number=1, last_staff_number=2)

    assert system.brace_groups() == [(1, 2)]


def test_an_opening_line_alone_is_no_brace() -> None:
    system = _system_of(staff_count=2)
    system.draw_opening_line()

    assert system.brace_groups() == []


def test_a_choir_bracket_is_no_brace() -> None:
    system = _system_of(staff_count=4)
    system.draw_opening_line()
    system.draw_bracket_around(first_staff_number=1, last_staff_number=4)

    assert system.brace_groups() == []


def test_choir_bracket_above_a_piano_brace_leaves_only_the_piano_group() -> None:
    system = _system_of(staff_count=4)
    system.draw_opening_line()
    system.draw_bracket_around(first_staff_number=1, last_staff_number=2)
    system.draw_brace_around(first_staff_number=3, last_staff_number=4)

    assert system.brace_groups() == [(3, 4)]


def test_an_organ_pedal_staff_below_the_brace_is_not_in_the_group() -> None:
    system = _system_of(staff_count=3)
    system.draw_opening_line()
    system.draw_brace_around(first_staff_number=1, last_staff_number=2)

    assert system.brace_groups() == [(1, 2)]


def test_a_brace_around_three_organ_staves_is_one_group() -> None:
    system = _system_of(staff_count=3)
    system.draw_opening_line()
    system.draw_brace_around(first_staff_number=1, last_staff_number=3)

    assert system.brace_groups() == [(1, 3)]


def test_the_middle_staves_of_a_brace_around_four_are_not_their_own_group() -> None:
    system = _system_of(staff_count=4)
    system.draw_opening_line()
    system.draw_brace_around(first_staff_number=1, last_staff_number=4)

    assert system.brace_groups() == [(1, 4)]


def test_staves_around_a_braced_pair_are_not_in_the_group() -> None:
    system = _system_of(staff_count=4)
    system.draw_opening_line()
    system.draw_brace_around(first_staff_number=2, last_staff_number=3)

    assert system.brace_groups() == [(2, 3)]


def test_two_braces_below_each_other_are_two_groups_from_top_to_bottom() -> None:
    system = _system_of(staff_count=4)
    system.draw_opening_line()
    system.draw_brace_around(first_staff_number=1, last_staff_number=2)
    system.draw_brace_around(first_staff_number=3, last_staff_number=4)

    assert system.brace_groups() == [(1, 2), (3, 4)]


@pytest.mark.parametrize("tip_height_share", [0.3, 0.35, 0.7])
def test_a_hand_drawn_brace_with_its_tip_off_center_is_found(tip_height_share: float) -> None:
    system = _system_of(staff_count=2)
    brace = DrawnBrace(
        tip_x=TIP_X,
        first_staff=system.staves[0],
        last_staff=system.staves[1],
        tip_height_share=tip_height_share,
    )
    draw_brace(page=system.page, brace=brace)

    assert system.brace_groups() == [(1, 2)]


def test_a_brace_on_slanted_staves_is_found() -> None:
    system = _system_of(staff_count=2, slope=0.02)
    system.draw_opening_line()
    system.draw_brace_around(first_staff_number=1, last_staff_number=2)

    assert system.brace_groups() == [(1, 2)]


def test_a_brace_interrupted_by_a_faint_spot_is_found() -> None:
    system = _system_of(staff_count=2)
    system.draw_opening_line()
    system.draw_brace_around(first_staff_number=1, last_staff_number=2)
    system.page[195:197, :STAFF_LEFT] = 255

    assert system.brace_groups() == [(1, 2)]


def test_a_part_label_left_of_an_opening_line_is_no_brace() -> None:
    system = _system_of(staff_count=2)
    system.draw_opening_line()
    label_top = FIRST_TOP_LINE_Y + 120
    system.page[label_top : label_top + 20, 5 : STAFF_LEFT - 5] = PEN

    assert system.brace_groups() == []


def test_a_leaning_opening_line_is_no_brace() -> None:
    system = _system_of(staff_count=2)
    opening_line = DrawnBarLine(
        x=STAFF_LEFT, upper_staff=system.staves[0], lower_staff=system.staves[1]
    )
    draw_leaning_bar_line(page=system.page, bar_line=opening_line, drift=10)

    assert system.brace_groups() == []


def test_a_slowly_bending_opening_line_is_no_brace() -> None:
    system = _system_of(staff_count=2)
    opening_line = DrawnBarLine(
        x=STAFF_LEFT, upper_staff=system.staves[0], lower_staff=system.staves[1]
    )
    slow_bend = DrawnWave(amplitude=12, period=2 * (STAFF_DISTANCE + 4 * LINE_GAP))
    draw_wavy_line(page=system.page, line=opening_line, wave=slow_bend)

    assert system.brace_groups() == []


@pytest.mark.parametrize("amplitude", [2, 3, 4, 5])
@pytest.mark.parametrize("period", [60, 100, 160])
def test_a_shaky_opening_line_is_no_brace(*, amplitude: int, period: int) -> None:
    system = _system_of(staff_count=2)
    opening_line = DrawnBarLine(
        x=STAFF_LEFT, upper_staff=system.staves[0], lower_staff=system.staves[1]
    )
    wave = DrawnWave(amplitude=amplitude, period=period)
    draw_wavy_line(page=system.page, line=opening_line, wave=wave)

    assert system.brace_groups() == []


@pytest.mark.parametrize("mark_height", [5, 10, 24])
@pytest.mark.parametrize("mark_width", [5, 12, 20])
def test_a_mark_touching_the_opening_line_is_no_brace(*, mark_height: int, mark_width: int) -> None:
    system = _system_of(staff_count=2)
    system.draw_opening_line()
    mark_top = FIRST_TOP_LINE_Y + 125
    system.page[mark_top : mark_top + mark_height, STAFF_LEFT - mark_width : STAFF_LEFT] = PEN

    assert system.brace_groups() == []


def test_a_mark_touching_a_choir_bracket_is_no_brace() -> None:
    system = _system_of(staff_count=4)
    system.draw_opening_line()
    system.draw_bracket_around(first_staff_number=1, last_staff_number=4)
    system.page[400:410, BRACKET_LEFT - 8 : BRACKET_LEFT] = PEN

    assert system.brace_groups() == []


def test_a_brace_between_a_bracket_and_the_opening_line_is_found() -> None:
    system = _system_of(staff_count=4)
    system.draw_opening_line()
    system.page[FIRST_TOP_LINE_Y : FIRST_TOP_LINE_Y + 3 * STAFF_DISTANCE + 4 * LINE_GAP, 1:5] = PEN
    system.draw_brace_around(first_staff_number=2, last_staff_number=3)

    assert system.brace_groups() == [(2, 3)]


def test_a_brace_outside_a_choir_bracket_is_found() -> None:
    system = _system_of(staff_count=4)
    system.draw_opening_line()
    system.draw_bracket_around(first_staff_number=1, last_staff_number=4)
    brace = DrawnBrace(tip_x=0, first_staff=system.staves[1], last_staff=system.staves[2])
    draw_brace(page=system.page, brace=brace)

    assert system.brace_groups() == [(2, 3)]


def test_a_brace_that_starts_and_ends_inside_its_staves_is_found() -> None:
    system = _system_of(staff_count=2)
    system.draw_opening_line()
    distance_inside = 30
    brace = DrawnBrace(
        tip_x=TIP_X,
        first_staff=DrawnStaff(top_line_y=system.staves[0].top_line_y + distance_inside),
        last_staff=DrawnStaff(top_line_y=system.staves[1].top_line_y - distance_inside),
    )
    draw_brace(page=system.page, brace=brace)

    assert system.brace_groups() == [(1, 2)]


@pytest.mark.parametrize("line_thickness", [2, 4, 6])
def test_staff_lines_sticking_out_left_of_the_opening_line_are_no_brace(
    line_thickness: int,
) -> None:
    system = _system_of(staff_count=2)
    system.thicken_staff_lines(line_thickness=line_thickness)
    opening_line = DrawnBarLine(
        x=STAFF_LEFT + 15, upper_staff=system.staves[0], lower_staff=system.staves[1]
    )
    draw_bar_line(page=system.page, bar_line=opening_line)

    assert system.brace_groups() == []


def test_unjoined_staves_have_no_brace_group() -> None:
    system = _system_of(staff_count=2)

    assert system.brace_groups() == []


def test_a_single_staff_has_no_brace_group() -> None:
    system = _system_of(staff_count=1)

    assert system.brace_groups() == []


def test_overlapping_staves_have_no_brace_group() -> None:
    system = _system_of(staff_count=1)
    ink = ink_of(system.page)
    staff = find_staves(ink)[0]
    placed_staff = PlacedStaff(staff=staff, extent=staff_extent(ink=ink, staff=staff))

    brace_groups: list[BraceGroup] = find_brace_groups(
        ink=ink, placed_staves=[placed_staff, placed_staff]
    )

    assert brace_groups == []


def test_a_stroke_only_in_the_gap_is_no_brace() -> None:
    system = _system_of(staff_count=2)
    first_gap_row = FIRST_TOP_LINE_Y + 4 * LINE_GAP
    system.page[first_gap_row : first_gap_row + 5 * LINE_GAP, STAFF_LEFT - 10] = PEN

    assert system.brace_groups() == []

import pytest

from app.domain.score.basics.provenance import BoundingBox
from app.domain.shared.validation import InvalidDomainValueError
from app.domain.sheet.layout import (
    BarLinePosition,
    BraceGroup,
    StaffLayout,
    SystemLayout,
)


def _staff(*, staff_number: int, top: float) -> StaffLayout:
    return StaffLayout(
        staff_number=staff_number, box=BoundingBox(x0=0.1, y0=top, x1=0.9, y1=top + 0.05)
    )


def _system(*, system_number: int, top: float, staff_count: int) -> SystemLayout:
    staves = tuple(
        _staff(staff_number=staff_index + 1, top=top + 0.1 * staff_index)
        for staff_index in range(staff_count)
    )
    return SystemLayout(system_number=system_number, staves=staves)


def test_system_box_surrounds_all_its_staves() -> None:
    system = SystemLayout(
        system_number=1,
        staves=(
            StaffLayout(staff_number=1, box=BoundingBox(x0=0.1, y0=0.1, x1=0.8, y1=0.15)),
            StaffLayout(staff_number=2, box=BoundingBox(x0=0.12, y0=0.2, x1=0.9, y1=0.25)),
        ),
    )

    assert system.box == BoundingBox(x0=0.1, y0=0.1, x1=0.9, y1=0.25)


def test_staves_must_be_ordered_from_top_to_bottom() -> None:
    staves = (_staff(staff_number=1, top=0.3), _staff(staff_number=2, top=0.1))

    with pytest.raises(InvalidDomainValueError, match="top to bottom"):
        SystemLayout(system_number=1, staves=staves)


def _bar_line_at(*, x: float, is_joined_to_staff_below: bool = False) -> BarLinePosition:
    return BarLinePosition(
        box=BoundingBox(x0=x, y0=0.1, x1=x + 0.002, y1=0.15),
        is_joined_to_staff_below=is_joined_to_staff_below,
    )


def _staff_with_bar_lines(
    *, bar_lines: tuple[BarLinePosition, ...], ends_with_bar_line: bool
) -> StaffLayout:
    return StaffLayout(
        staff_number=1,
        box=BoundingBox(x0=0.1, y0=0.1, x1=0.9, y1=0.15),
        bar_lines=bar_lines,
        ends_with_bar_line=ends_with_bar_line,
    )


def test_each_bar_line_ends_a_measure_and_the_music_after_the_last_is_one_more() -> None:
    staff = _staff_with_bar_lines(
        bar_lines=(_bar_line_at(x=0.3), _bar_line_at(x=0.6)), ends_with_bar_line=False
    )

    assert staff.measure_count == 3


def test_a_closing_bar_line_leaves_no_measure_after_it() -> None:
    staff = _staff_with_bar_lines(
        bar_lines=(_bar_line_at(x=0.3), _bar_line_at(x=0.89)), ends_with_bar_line=True
    )

    assert staff.measure_count == 2


def test_overlapping_bar_lines_are_rejected() -> None:
    bar_lines = (_bar_line_at(x=0.3), _bar_line_at(x=0.301))

    with pytest.raises(InvalidDomainValueError, match="left to right"):
        _staff_with_bar_lines(bar_lines=bar_lines, ends_with_bar_line=False)


def _system_with_brace_groups(*, brace_groups: tuple[BraceGroup, ...]) -> SystemLayout:
    staves = _system(system_number=1, top=0.05, staff_count=4).staves
    return SystemLayout(system_number=1, staves=staves, brace_groups=brace_groups)


def test_brace_groups_sharing_a_staff_are_rejected() -> None:
    upper_group = BraceGroup(first_staff_number=1, last_staff_number=2)
    lower_group = BraceGroup(first_staff_number=2, last_staff_number=3)

    with pytest.raises(InvalidDomainValueError, match="brace groups"):
        _system_with_brace_groups(brace_groups=(upper_group, lower_group))

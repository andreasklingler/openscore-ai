import pytest

from app.domain.score.basics.provenance import (
    BoundingBox,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.domain.sheet.layout import (
    BarLinePosition,
    BraceGroup,
    PageLayout,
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


def test_page_layout_gives_the_staff_count_of_each_system() -> None:
    layout = PageLayout(
        systems=(
            _system(system_number=1, top=0.05, staff_count=4),
            _system(system_number=2, top=0.5, staff_count=3),
        )
    )

    assert layout.staff_counts == (4, 3)


def test_page_layout_without_systems_is_allowed() -> None:
    layout = PageLayout(systems=())

    assert layout.staff_counts == ()


def test_system_without_staves_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="staves must not be empty"):
        SystemLayout(system_number=1, staves=())


def test_staff_numbers_must_count_from_one() -> None:
    staves = (_staff(staff_number=2, top=0.1), _staff(staff_number=3, top=0.2))

    with pytest.raises(InvalidDomainValueError, match="staff numbers"):
        SystemLayout(system_number=1, staves=staves)


def test_staves_must_be_ordered_from_top_to_bottom() -> None:
    staves = (_staff(staff_number=1, top=0.3), _staff(staff_number=2, top=0.1))

    with pytest.raises(InvalidDomainValueError, match="top to bottom"):
        SystemLayout(system_number=1, staves=staves)


def test_system_numbers_must_count_from_one() -> None:
    systems = (
        _system(system_number=1, top=0.05, staff_count=1),
        _system(system_number=3, top=0.5, staff_count=1),
    )

    with pytest.raises(InvalidDomainValueError, match="system numbers"):
        PageLayout(systems=systems)


def test_systems_must_be_ordered_from_top_to_bottom() -> None:
    systems = (
        _system(system_number=1, top=0.5, staff_count=1),
        _system(system_number=2, top=0.05, staff_count=1),
    )

    with pytest.raises(InvalidDomainValueError, match="top to bottom"):
        PageLayout(systems=systems)


def test_staff_number_below_one_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="staff_number"):
        _staff(staff_number=0, top=0.1)


def test_system_number_below_one_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="system_number"):
        _system(system_number=0, top=0.1, staff_count=1)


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


def test_a_staff_without_bar_lines_is_one_measure() -> None:
    staff = _staff(staff_number=1, top=0.1)

    assert staff.measure_count == 1


def test_a_staff_without_bar_lines_cannot_end_with_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="without bar lines"):
        _staff_with_bar_lines(bar_lines=(), ends_with_bar_line=True)


def test_bar_lines_must_be_ordered_from_left_to_right() -> None:
    bar_lines = (_bar_line_at(x=0.6), _bar_line_at(x=0.3))

    with pytest.raises(InvalidDomainValueError, match="left to right"):
        _staff_with_bar_lines(bar_lines=bar_lines, ends_with_bar_line=False)


def test_overlapping_bar_lines_are_rejected() -> None:
    bar_lines = (_bar_line_at(x=0.3), _bar_line_at(x=0.301))

    with pytest.raises(InvalidDomainValueError, match="left to right"):
        _staff_with_bar_lines(bar_lines=bar_lines, ends_with_bar_line=False)


def test_bar_lines_of_the_bottom_staff_cannot_join_a_staff_below() -> None:
    bottom_staff = StaffLayout(
        staff_number=2,
        box=BoundingBox(x0=0.1, y0=0.2, x1=0.9, y1=0.25),
        bar_lines=(_bar_line_at(x=0.5, is_joined_to_staff_below=True),),
    )
    staves = (_staff(staff_number=1, top=0.1), bottom_staff)

    with pytest.raises(InvalidDomainValueError, match="bottom staff"):
        SystemLayout(system_number=1, staves=staves)


def test_page_layout_with_bar_lines_must_say_they_were_searched() -> None:
    staff = _staff_with_bar_lines(bar_lines=(_bar_line_at(x=0.3),), ends_with_bar_line=False)
    system = SystemLayout(system_number=1, staves=(staff,))

    with pytest.raises(InvalidDomainValueError, match="searched"):
        PageLayout(systems=(system,), bar_lines_were_searched=False)


def _system_with_brace_groups(*, brace_groups: tuple[BraceGroup, ...]) -> SystemLayout:
    staves = _system(system_number=1, top=0.05, staff_count=4).staves
    return SystemLayout(system_number=1, staves=staves, brace_groups=brace_groups)


def test_a_system_can_have_brace_groups_right_below_each_other() -> None:
    upper_group = BraceGroup(first_staff_number=1, last_staff_number=2)
    lower_group = BraceGroup(first_staff_number=3, last_staff_number=4)

    system = _system_with_brace_groups(brace_groups=(upper_group, lower_group))

    assert system.brace_groups == (upper_group, lower_group)


def test_a_brace_group_counts_its_staves() -> None:
    brace_group = BraceGroup(first_staff_number=2, last_staff_number=4)

    assert brace_group.staff_count == 3


def test_a_brace_group_of_one_staff_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="last_staff_number"):
        BraceGroup(first_staff_number=2, last_staff_number=2)


def test_a_brace_group_starts_at_staff_one_or_later() -> None:
    with pytest.raises(InvalidDomainValueError, match="first_staff_number"):
        BraceGroup(first_staff_number=0, last_staff_number=2)


def test_brace_groups_sharing_a_staff_are_rejected() -> None:
    upper_group = BraceGroup(first_staff_number=1, last_staff_number=2)
    lower_group = BraceGroup(first_staff_number=2, last_staff_number=3)

    with pytest.raises(InvalidDomainValueError, match="brace groups"):
        _system_with_brace_groups(brace_groups=(upper_group, lower_group))


def test_a_brace_group_reaching_below_the_system_is_rejected() -> None:
    brace_group = BraceGroup(first_staff_number=4, last_staff_number=5)

    with pytest.raises(InvalidDomainValueError, match="staves of its system"):
        _system_with_brace_groups(brace_groups=(brace_group,))

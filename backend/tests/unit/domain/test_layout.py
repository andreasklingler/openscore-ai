import pytest

from app.domain.layout import PageLayout, StaffLayout, SystemLayout
from app.domain.score.provenance import BoundingBox
from app.domain.validation import InvalidDomainValueError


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

import pytest

from app.domain.score.basics.element_id import ElementId
from app.domain.shared.validation import InvalidDomainValueError
from app.domain.sheet.pages import (
    MultiStaffPage,
    PageMeasure,
    PageStaff,
    PageSystem,
)
from tests.unit.domain.sample_elements import sample_provenance, sample_voice


def staff_with_measures(*, staff_number: int, measure_count: int) -> PageStaff:
    measures = tuple(
        PageMeasure(
            element_id=ElementId(f"P{staff_number}-pg1-m{column}"),
            voices=(sample_voice(f"P{staff_number}-pg1-m{column}-v1-e1"),),
            provenance=sample_provenance(),
        )
        for column in range(1, measure_count + 1)
    )
    return PageStaff(staff_number=staff_number, measures=measures)


def test_page_system_rejects_staves_with_different_measure_counts() -> None:
    staves = (
        staff_with_measures(staff_number=1, measure_count=2),
        staff_with_measures(staff_number=2, measure_count=1),
    )

    with pytest.raises(InvalidDomainValueError, match="same measure count"):
        PageSystem(system_number=1, staves=staves)


def test_multi_staff_page_rejects_a_skipped_system() -> None:
    staves = (staff_with_measures(staff_number=1, measure_count=1),)
    systems = (
        PageSystem(system_number=1, staves=staves),
        PageSystem(system_number=3, staves=staves),
    )

    with pytest.raises(InvalidDomainValueError, match="system numbers"):
        MultiStaffPage(page_number=1, systems=systems)

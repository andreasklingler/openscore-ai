from collections.abc import Sequence

import pytest

from app.domain.assembly import PartIdentity
from app.domain.pages import MultiStaffPage, PageStaff, PageSystem
from app.domain.part_assignment import (
    AssignedVoice,
    PartAssignment,
    StaffAssignment,
    StaffCountMismatch,
    StaffPosition,
    part_id_for_staff,
    staff_assignments_from_pages,
)
from app.domain.score.element_id import ElementId
from app.domain.validation import InvalidDomainValueError


def _system(*, system_number: int, part_labels: Sequence[str | None]) -> PageSystem:
    staves = tuple(
        PageStaff(staff_number=staff_number, part_label=part_label, measures=())
        for staff_number, part_label in enumerate(part_labels, start=1)
    )
    return PageSystem(system_number=system_number, staves=staves)


def _page_with_staff_counts(*, page_number: int, staff_counts: Sequence[int]) -> MultiStaffPage:
    systems = tuple(
        _system(system_number=system_number, part_labels=[None] * staff_count)
        for system_number, staff_count in enumerate(staff_counts, start=1)
    )
    return MultiStaffPage(page_number=page_number, systems=systems)


def _part_names(part_assignment: PartAssignment) -> list[str]:
    return [part.name for part in part_assignment.parts]


def _assignment(*, position: StaffPosition, part_id: str) -> StaffAssignment:
    return StaffAssignment(position=position, voices=(AssignedVoice(part_id=ElementId(part_id)),))


FIRST_POSITION = StaffPosition(page_number=1, system_number=1, staff_number=1)
SOPRANO = PartIdentity(element_id=ElementId("P1"), name="Soprano")


def test_kth_staff_of_every_system_belongs_to_part_k() -> None:
    first_page = _page_with_staff_counts(page_number=1, staff_counts=[2, 2])
    second_page = _page_with_staff_counts(page_number=2, staff_counts=[2])

    part_assignment = staff_assignments_from_pages([second_page, first_page])

    assert part_assignment.staff_assignments == (
        _assignment(position=FIRST_POSITION, part_id="P1"),
        _assignment(
            position=StaffPosition(page_number=1, system_number=1, staff_number=2), part_id="P2"
        ),
        _assignment(
            position=StaffPosition(page_number=1, system_number=2, staff_number=1), part_id="P1"
        ),
        _assignment(
            position=StaffPosition(page_number=1, system_number=2, staff_number=2), part_id="P2"
        ),
        _assignment(
            position=StaffPosition(page_number=2, system_number=1, staff_number=1), part_id="P1"
        ),
        _assignment(
            position=StaffPosition(page_number=2, system_number=1, staff_number=2), part_id="P2"
        ),
    )
    assert part_assignment.staff_count_mismatches == ()


def test_parts_are_named_by_the_labels_of_the_first_system() -> None:
    page = MultiStaffPage(
        page_number=1,
        systems=(
            _system(system_number=1, part_labels=["Soprano", "A."]),
            _system(system_number=2, part_labels=["S.", "Alto"]),
        ),
    )

    part_assignment = staff_assignments_from_pages([page])

    assert part_assignment.parts == (
        PartIdentity(element_id=ElementId("P1"), name="Soprano"),
        PartIdentity(element_id=ElementId("P2"), name="A."),
    )


def test_first_system_is_on_the_lowest_page_that_has_a_system() -> None:
    title_page = MultiStaffPage(page_number=1, systems=())
    second_page = MultiStaffPage(
        page_number=2, systems=(_system(system_number=1, part_labels=["Sopran"]),)
    )
    third_page = MultiStaffPage(
        page_number=3, systems=(_system(system_number=1, part_labels=["S."]),)
    )

    part_assignment = staff_assignments_from_pages([third_page, second_page, title_page])

    assert _part_names(part_assignment) == ["Sopran"]


def test_part_without_a_label_in_the_first_system_gets_a_numbered_name() -> None:
    page = MultiStaffPage(
        page_number=1,
        systems=(
            _system(system_number=1, part_labels=["Soprano", None]),
            _system(system_number=2, part_labels=["Soprano", "Alto"]),
        ),
    )

    part_assignment = staff_assignments_from_pages([page])

    assert _part_names(part_assignment) == ["Soprano", "Part 2"]


def test_short_first_system_still_names_the_parts_and_is_reported() -> None:
    page = MultiStaffPage(
        page_number=1,
        systems=(
            _system(system_number=1, part_labels=["Soprano", "Bass"]),
            _system(system_number=2, part_labels=["S.", "A.", "B."]),
            _system(system_number=3, part_labels=["S.", "A.", "B."]),
        ),
    )

    part_assignment = staff_assignments_from_pages([page])

    assert _part_names(part_assignment) == ["Soprano", "Bass", "Part 3"]
    assert part_assignment.staff_count_mismatches == (
        StaffCountMismatch(page_number=1, expected_staff_count=3, staff_counts=(2, 3, 3)),
    )


def test_larger_system_adds_a_part_and_is_reported() -> None:
    page = _page_with_staff_counts(page_number=1, staff_counts=[2, 3, 2])

    part_assignment = staff_assignments_from_pages([page])

    assert _part_names(part_assignment) == ["Part 1", "Part 2", "Part 3"]
    assert part_assignment.staff_count_mismatches == (
        StaffCountMismatch(page_number=1, expected_staff_count=2, staff_counts=(2, 3, 2)),
    )


def test_page_that_differs_from_the_rest_of_the_sheet_is_reported() -> None:
    first_page = _page_with_staff_counts(page_number=1, staff_counts=[4, 4, 4])
    second_page = _page_with_staff_counts(page_number=2, staff_counts=[3, 3])

    part_assignment = staff_assignments_from_pages([first_page, second_page])

    assert part_assignment.staff_count_mismatches == (
        StaffCountMismatch(page_number=2, expected_staff_count=4, staff_counts=(3, 3)),
    )


def test_larger_staff_count_is_expected_on_a_tie() -> None:
    page = _page_with_staff_counts(page_number=1, staff_counts=[3, 4])

    part_assignment = staff_assignments_from_pages([page])

    assert part_assignment.staff_count_mismatches == (
        StaffCountMismatch(page_number=1, expected_staff_count=4, staff_counts=(3, 4)),
    )


def test_pages_without_systems_give_no_parts() -> None:
    page = MultiStaffPage(page_number=1, systems=())

    part_assignment = staff_assignments_from_pages([page])

    assert part_assignment == PartAssignment(parts=(), staff_assignments=())


def test_pages_with_the_same_number_are_rejected() -> None:
    page = _page_with_staff_counts(page_number=1, staff_counts=[1])

    with pytest.raises(InvalidDomainValueError, match="page numbers"):
        staff_assignments_from_pages([page, page])


def test_mismatch_names_the_systems_whose_part_mapping_is_a_guess() -> None:
    mismatch = StaffCountMismatch(page_number=1, expected_staff_count=4, staff_counts=(3, 4, 5))

    assert mismatch.guessed_system_numbers == (1, 3)


def test_mismatch_without_a_differing_system_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="no system differs"):
        StaffCountMismatch(page_number=1, expected_staff_count=4, staff_counts=(4, 4))


def test_part_id_counts_staves_from_the_top() -> None:
    assert part_id_for_staff(staff_number=3) == "P3"


def test_staff_position_rejects_page_number_below_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="page_number"):
        StaffPosition(page_number=0, system_number=1, staff_number=1)


def test_staff_position_rejects_system_number_below_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="system_number"):
        StaffPosition(page_number=1, system_number=0, staff_number=1)


def test_staff_position_rejects_staff_number_below_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="staff_number"):
        StaffPosition(page_number=1, system_number=1, staff_number=0)


def test_assigned_voice_rejects_staff_number_below_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="staff_number_in_part"):
        AssignedVoice(part_id=ElementId("P1"), staff_number_in_part=0)


def test_staff_assignment_rejects_no_voices() -> None:
    with pytest.raises(InvalidDomainValueError, match="voices"):
        StaffAssignment(position=FIRST_POSITION, voices=())


def test_part_assignment_rejects_a_staff_assigned_twice() -> None:
    assignment = _assignment(position=FIRST_POSITION, part_id="P1")

    with pytest.raises(InvalidDomainValueError, match="staff positions"):
        PartAssignment(parts=(SOPRANO,), staff_assignments=(assignment, assignment))


def test_part_assignment_rejects_a_part_listed_twice() -> None:
    with pytest.raises(InvalidDomainValueError, match="part ids"):
        PartAssignment(parts=(SOPRANO, SOPRANO), staff_assignments=())


def test_part_assignment_rejects_an_unknown_part() -> None:
    assignment = _assignment(position=FIRST_POSITION, part_id="P2")

    with pytest.raises(InvalidDomainValueError, match="unknown parts"):
        PartAssignment(parts=(SOPRANO,), staff_assignments=(assignment,))

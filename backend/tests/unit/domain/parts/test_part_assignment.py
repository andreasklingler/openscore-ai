import pytest

from app.domain.parts.part_assignment import (
    AssignedVoice,
    PartAssignment,
    StaffAssignment,
    StaffPosition,
)
from app.domain.parts.part_identity import (
    PartIdentity,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)


def _assignment(*, position: StaffPosition, part_id: str) -> StaffAssignment:
    return StaffAssignment(position=position, voices=(AssignedVoice(part_id=ElementId(part_id)),))


FIRST_POSITION = StaffPosition(page_number=1, system_number=1, staff_number=1)
SOPRANO = PartIdentity(element_id=ElementId("P1"), name="Soprano")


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

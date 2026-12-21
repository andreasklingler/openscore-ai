"""The layout of a page: its systems and the staves in each system.

A system is a group of staves read together, top to bottom, like one line of text: in a choir
score, one staff per part. Image analysis finds the layout before the AI reads the page, so the
prompt can say how many systems and staves to fill, and checks can compare the AI's reading with
what the image shows. Boxes are relative to the page, like `BoundingBox` everywhere else.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.score.provenance import BoundingBox
from app.domain.validation import InvalidDomainValueError, require_at_least, require_not_empty

FIRST_NUMBER = 1
"""Systems on a page and staves in a system are counted from 1, top to bottom."""


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffLayout:
    """One five-line staff in a system.

    Attributes:
        staff_number: The staff's place in its system, 1 for the top staff.
        box: From the staff's left to its right end, and from its top line to its bottom line.
    """

    staff_number: int
    box: BoundingBox

    def __post_init__(self) -> None:
        """Check that the staff number counts from 1."""
        require_at_least(field_name="staff_number", value=self.staff_number, minimum=FIRST_NUMBER)


@dataclass(frozen=True, slots=True, kw_only=True)
class SystemLayout:
    """A group of staves that are read together, top to bottom.

    Attributes:
        system_number: The system's place on its page, 1 for the top system.
        staves: The system's staves, numbered 1, 2, ... from the top.
    """

    system_number: int
    staves: tuple[StaffLayout, ...]

    def __post_init__(self) -> None:
        """Check the system number and that the staves are numbered 1, 2, ... from the top."""
        require_at_least(field_name="system_number", value=self.system_number, minimum=FIRST_NUMBER)
        require_not_empty(field_name="staves", values=self.staves)
        staff_numbers = [staff.staff_number for staff in self.staves]
        _require_counted_from_one(field_name="staff numbers", numbers=staff_numbers)
        staff_tops = [staff.box.y0 for staff in self.staves]
        if staff_tops != sorted(staff_tops):
            message = "the staves of a system must be ordered from top to bottom"
            raise InvalidDomainValueError(message)

    @property
    def staff_count(self) -> int:
        """How many staves the system has."""
        return len(self.staves)

    @property
    def box(self) -> BoundingBox:
        """The smallest box around all staves of the system."""
        staff_boxes = [staff.box for staff in self.staves]
        return BoundingBox(
            x0=min(box.x0 for box in staff_boxes),
            y0=min(box.y0 for box in staff_boxes),
            x1=max(box.x1 for box in staff_boxes),
            y1=max(box.y1 for box in staff_boxes),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class PageLayout:
    """The systems found on one page, top to bottom.

    Attributes:
        systems: The page's systems, numbered 1, 2, ... from the top; empty when no staff was
            found, so the page has no usable layout.
    """

    systems: tuple[SystemLayout, ...]

    def __post_init__(self) -> None:
        """Check that the systems are numbered 1, 2, ... from the top."""
        system_numbers = [system.system_number for system in self.systems]
        _require_counted_from_one(field_name="system numbers", numbers=system_numbers)
        system_tops = [system.box.y0 for system in self.systems]
        if system_tops != sorted(system_tops):
            message = "the systems of a page must be ordered from top to bottom"
            raise InvalidDomainValueError(message)

    @property
    def staff_counts(self) -> tuple[int, ...]:
        """How many staves each system has, top system first."""
        return tuple(system.staff_count for system in self.systems)


def _require_counted_from_one(*, field_name: str, numbers: Sequence[int]) -> None:
    expected_numbers = list(range(FIRST_NUMBER, FIRST_NUMBER + len(numbers)))
    if list(numbers) != expected_numbers:
        message = f"{field_name} must be {tuple(expected_numbers)}, got {tuple(numbers)}"
        raise InvalidDomainValueError(message)

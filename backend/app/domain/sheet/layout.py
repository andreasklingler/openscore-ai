"""The layout of a page: its systems, their staves and braces, and the bar lines of each staff.

A system is a group of staves read together, top to bottom, like one line of text: in a choir
score, one staff per part. Image analysis finds the layout before the AI reads the page, so the
prompt can say how many systems and staves to fill, and checks can compare the AI's reading with
what the image shows. Boxes are relative to the page, like `BoundingBox` everywhere else.
"""

import itertools
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.score.basics.provenance import (
    BoundingBox,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
    require_not_empty,
)

FIRST_NUMBER = 1
"""Systems on a page and staves in a system are counted from 1, top to bottom."""


@dataclass(frozen=True, slots=True, kw_only=True)
class BarLinePosition:
    """A bar line found in a staff: a vertical stroke from the staff's top line to its bottom line.

    A double bar line (two strokes close together, as at the end of a piece) is one position.

    Attributes:
        box: From the stroke's left to its right edge, and from the staff's top line to its
            bottom line.
        is_joined_to_staff_below: Whether the stroke runs on through the gap to the next staff
            of the system, as bar lines drawn across a whole system do.
    """

    box: BoundingBox
    is_joined_to_staff_below: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffLayout:
    """One five-line staff in a system.

    Attributes:
        staff_number: The staff's place in its system, 1 for the top staff.
        box: From the staff's left to its right end, and from its top line to its bottom line.
        bar_lines: The bar lines that end a measure, left to right, not overlapping. A stroke at
            the staff's left end (the line that opens a system) ends no measure and is not one
            of them.
        ends_with_bar_line: Whether the last bar line closes the staff: no music follows it.
    """

    staff_number: int
    box: BoundingBox
    bar_lines: tuple[BarLinePosition, ...] = ()
    ends_with_bar_line: bool = False

    def __post_init__(self) -> None:
        """Check the staff number, the bar line order and that a closing bar line exists."""
        require_at_least(field_name="staff_number", value=self.staff_number, minimum=FIRST_NUMBER)
        for left_bar_line, right_bar_line in itertools.pairwise(self.bar_lines):
            if right_bar_line.box.x0 < left_bar_line.box.x1:
                message = "the bar lines of a staff must be ordered from left to right, apart"
                raise InvalidDomainValueError(message)
        if self.ends_with_bar_line and not self.bar_lines:
            message = "a staff without bar lines cannot end with a bar line"
            raise InvalidDomainValueError(message)

    @property
    def measure_count(self) -> int:
        """How many measures the bar lines mark off.

        Each bar line ends one measure; the music after the last bar line is one more, unless a
        bar line closes the staff. A staff without bar lines is one measure. Meaningful only
        where the page's `bar_lines_were_searched` is set.
        """
        measures_ended_by_bar_lines = len(self.bar_lines)
        if self.ends_with_bar_line:
            return measures_ended_by_bar_lines
        return measures_ended_by_bar_lines + 1


@dataclass(frozen=True, slots=True, kw_only=True)
class BraceGroup:
    """Neighbouring staves of a system that a curly brace joins at their left end.

    Usually the staves of one piano or organ part, but handwritten scores also draw a brace
    around choir staves or a family of instruments, so the group alone does not say which.

    Attributes:
        first_staff_number: The top staff of the group.
        last_staff_number: The bottom staff of the group, below the first one.
    """

    first_staff_number: int
    last_staff_number: int

    def __post_init__(self) -> None:
        """Check that the group has at least two staves."""
        require_at_least(
            field_name="first_staff_number", value=self.first_staff_number, minimum=FIRST_NUMBER
        )
        require_at_least(
            field_name="last_staff_number",
            value=self.last_staff_number,
            minimum=self.first_staff_number + 1,
        )

    @property
    def staff_count(self) -> int:
        """How many staves the brace joins."""
        return self.last_staff_number - self.first_staff_number + 1


@dataclass(frozen=True, slots=True, kw_only=True)
class SystemLayout:
    """A group of staves that are read together, top to bottom.

    Attributes:
        system_number: The system's place on its page, 1 for the top system.
        staves: The system's staves, numbered 1, 2, ... from the top.
        brace_groups: The staves joined by a curly brace, top to bottom, not overlapping. A
            square bracket makes no group.
    """

    system_number: int
    staves: tuple[StaffLayout, ...]
    brace_groups: tuple[BraceGroup, ...] = ()

    def __post_init__(self) -> None:
        """Check the system number, the numbers and order of the staves, and the brace groups."""
        require_at_least(field_name="system_number", value=self.system_number, minimum=FIRST_NUMBER)
        require_not_empty(field_name="staves", values=self.staves)
        staff_numbers = [staff.staff_number for staff in self.staves]
        _require_counted_from_one(field_name="staff numbers", numbers=staff_numbers)
        staff_tops = [staff.box.y0 for staff in self.staves]
        if staff_tops != sorted(staff_tops):
            message = "the staves of a system must be ordered from top to bottom"
            raise InvalidDomainValueError(message)
        bottom_staff = self.staves[-1]
        if any(bar_line.is_joined_to_staff_below for bar_line in bottom_staff.bar_lines):
            message = "the bottom staff of a system has no staff below to join"
            raise InvalidDomainValueError(message)
        self._check_brace_groups()

    def _check_brace_groups(self) -> None:
        for upper_group, lower_group in itertools.pairwise(self.brace_groups):
            if lower_group.first_staff_number <= upper_group.last_staff_number:
                message = "the brace groups of a system must be ordered top to bottom, apart"
                raise InvalidDomainValueError(message)
        if self.brace_groups and self.brace_groups[-1].last_staff_number > self.staff_count:
            message = "a brace group can only join staves of its system"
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
        bar_lines_were_searched: Whether image analysis looked for bar lines. If not, no staff
            has bar lines and `StaffLayout.measure_count` says nothing about the page.
    """

    systems: tuple[SystemLayout, ...]
    bar_lines_were_searched: bool = False

    def __post_init__(self) -> None:
        """Check the system numbers and order, and that bar lines come only from a search."""
        system_numbers = [system.system_number for system in self.systems]
        _require_counted_from_one(field_name="system numbers", numbers=system_numbers)
        system_tops = [system.box.y0 for system in self.systems]
        if system_tops != sorted(system_tops):
            message = "the systems of a page must be ordered from top to bottom"
            raise InvalidDomainValueError(message)
        has_bar_lines = any(staff.bar_lines for system in self.systems for staff in system.staves)
        if has_bar_lines and not self.bar_lines_were_searched:
            message = "a page layout with bar lines must say that bar lines were searched"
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

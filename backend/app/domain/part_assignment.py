"""Part assignment: decide which part each staff of the read pages belongs to.

In v2 every system shows every part on one staff, so part k is the k-th staff of every system,
and the part names come from the labels printed at the sheet's first system. See part assignment
in docs/spec/modules/layout.md. Pure domain code without I/O.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.domain.assembly import PartIdentity
from app.domain.pages import MultiStaffPage, PageSystem
from app.domain.score.element_id import ElementId, element_id_from_text
from app.domain.score.measure import FIRST_VOICE_NUMBER
from app.domain.score.provenance import FIRST_PAGE_NUMBER, FIRST_SYSTEM_NUMBER
from app.domain.score.signatures import FIRST_STAFF_NUMBER
from app.domain.validation import (
    InvalidDomainValueError,
    require_at_least,
    require_not_empty,
    require_unique,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffPosition:
    """Where a staff stands on the sheet.

    Attributes:
        page_number: The page in the uploaded PDF, counted from 1.
        system_number: The system on the page, counted from 1 from the top.
        staff_number: The staff in its system, counted from 1 from the top.
    """

    page_number: int
    system_number: int
    staff_number: int

    def __post_init__(self) -> None:
        """Check that all numbers are counted from 1."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )
        require_at_least(
            field_name="system_number", value=self.system_number, minimum=FIRST_SYSTEM_NUMBER
        )
        require_at_least(
            field_name="staff_number", value=self.staff_number, minimum=FIRST_STAFF_NUMBER
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AssignedVoice:
    """A part written on a staff.

    Attributes:
        part_id: The part, e.g. `P2`.
        staff_number_in_part: Which of the part's own staves this is, counted from 1. Not the
            staff's place in its system.
        read_voice_number: The voice as read on the staff: 1 for the only voice or the one
            with stems up, 2 for stems down.
        voice_number_in_part: The part's voice line that voice belongs to, counted from 1.
    """

    part_id: ElementId
    staff_number_in_part: int = FIRST_STAFF_NUMBER
    read_voice_number: int = FIRST_VOICE_NUMBER
    voice_number_in_part: int = FIRST_VOICE_NUMBER

    def __post_init__(self) -> None:
        """Check that the staff and voice numbers are counted from 1."""
        require_at_least(
            field_name="staff_number_in_part",
            value=self.staff_number_in_part,
            minimum=FIRST_STAFF_NUMBER,
        )
        require_at_least(
            field_name="read_voice_number",
            value=self.read_voice_number,
            minimum=FIRST_VOICE_NUMBER,
        )
        require_at_least(
            field_name="voice_number_in_part",
            value=self.voice_number_in_part,
            minimum=FIRST_VOICE_NUMBER,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffAssignment:
    """Which part or parts one staff holds.

    Attributes:
        position: The staff on the sheet.
        voices: The voices written on the staff. v2 has one; v3 has one per voice number read
            on the staff, which can name the same part twice.
    """

    position: StaffPosition
    voices: tuple[AssignedVoice, ...]

    def __post_init__(self) -> None:
        """Check that the staff holds at least one part."""
        require_not_empty(field_name="voices", values=self.voices)


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffCountMismatch:
    """A page with a system that has more or fewer staves than expected: page issue data.

    Attributes:
        page_number: The page in the uploaded PDF, counted from 1.
        expected_staff_count: The staff count most systems of the sheet have.
        staff_counts: How many staves each system of the page has, top system first.
    """

    page_number: int
    expected_staff_count: int
    staff_counts: tuple[int, ...]

    def __post_init__(self) -> None:
        """Check the page number and that some system differs from the expected count."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )
        if len(self.guessed_system_numbers) == 0:
            message = f"no system differs from {self.expected_staff_count} staves"
            raise InvalidDomainValueError(message)

    @property
    def guessed_system_numbers(self) -> tuple[int, ...]:
        """The systems with an unexpected staff count.

        Their staves are assigned by position although a part may be missing in between, so
        their part mapping is only a guess. The page issue must say so.
        """
        return tuple(
            system_number
            for system_number, staff_count in enumerate(
                self.staff_counts, start=FIRST_SYSTEM_NUMBER
            )
            if staff_count != self.expected_staff_count
        )


class SurveyNotice(StrEnum):
    """Why the sheet survey does not name the parts, to be told to the user."""

    NO_SURVEY = "no_survey"
    STAFF_COUNT_DIFFERS = "staff_count_differs"
    CHOICE_STAFF_COUNT_DIFFERS = "choice_staff_count_differs"


@dataclass(frozen=True, slots=True, kw_only=True)
class PartAssignment:
    """The parts of a sheet and which staff belongs to which part.

    Attributes:
        parts: The parts from top to bottom, as many as the largest system has staves; empty
            when no page holds a system.
        staff_assignments: One per staff, in reading order: by page, system and staff.
        staff_count_mismatches: One per page with an unexpected staff count, in page order.
        skipped_positions: Staves of parts the user skipped; they have no assignment (v3).
        guessed_positions: Staves whose part is only a guess (v3).
        survey_notice: Why the parts are not named by the sheet survey; None when they are, or
            no survey was asked for.
    """

    parts: tuple[PartIdentity, ...]
    staff_assignments: tuple[StaffAssignment, ...]
    staff_count_mismatches: tuple[StaffCountMismatch, ...] = ()
    skipped_positions: frozenset[StaffPosition] = frozenset()
    guessed_positions: frozenset[StaffPosition] = frozenset()
    survey_notice: SurveyNotice | None = None

    def __post_init__(self) -> None:
        """Check that parts and staves are listed once and staves name only known parts."""
        part_ids = [part.element_id for part in self.parts]
        require_unique(field_name="part ids", values=part_ids)
        positions = [assignment.position for assignment in self.staff_assignments]
        require_unique(field_name="staff positions", values=positions)
        assigned_part_ids = {
            voice.part_id for assignment in self.staff_assignments for voice in assignment.voices
        }
        unknown_part_ids = assigned_part_ids.difference(part_ids)
        if unknown_part_ids:
            message = f"staves are assigned to unknown parts: {sorted(unknown_part_ids)}"
            raise InvalidDomainValueError(message)


def part_id_for_staff(*, staff_number: int) -> ElementId:
    """Return the part id of the k-th staff of a system: `Pk`.

    The page conversion builds measure and event ids from the same part id.

    Args:
        staff_number: The staff in its system, counted from 1 from the top.
    """
    return element_id_from_text(f"P{staff_number}")


def staff_positions_on_page(page: MultiStaffPage) -> list[StaffPosition]:
    """Return the position of every staff on a page, in reading order.

    Args:
        page: A page that was read.
    """
    return [
        StaffPosition(
            page_number=page.page_number,
            system_number=system.system_number,
            staff_number=staff.staff_number,
        )
        for system in page.systems
        for staff in system.staves
    ]


def staff_assignments_from_pages(pages: Sequence[MultiStaffPage]) -> PartAssignment:
    """Assign every staff of the read pages to a part by its place in its system.

    A staff is never left out: a system with more staves than the others adds parts, and a
    system with fewer staves leaves the last parts without a staff. Both are reported as a
    mismatch, because the part mapping of such a system is only a guess.

    Args:
        pages: The pages that were read, in any order. Failed pages have no staves to assign.

    Returns:
        The parts, the assignment of every staff, and the pages with unexpected staff counts.

    Raises:
        InvalidDomainValueError: If two pages have the same page number.
    """
    page_numbers = [page.page_number for page in pages]
    require_unique(field_name="page numbers", values=page_numbers)
    pages_in_order = sorted(pages, key=_page_number_of)
    systems_in_order = [system for page in pages_in_order for system in page.systems]
    if len(systems_in_order) == 0:
        return PartAssignment(parts=(), staff_assignments=())
    return PartAssignment(
        parts=_parts_named_by_first_system(systems_in_order),
        staff_assignments=_staff_assignments_by_position(pages_in_order),
        staff_count_mismatches=_staff_count_mismatches(
            pages=pages_in_order, expected_staff_count=_most_common_staff_count(systems_in_order)
        ),
    )


def _page_number_of(page: MultiStaffPage) -> int:
    return page.page_number


def _parts_named_by_first_system(
    systems_in_order: Sequence[PageSystem],
) -> tuple[PartIdentity, ...]:
    """Build one part per staff of the largest system, named by the first system's labels."""
    first_system = systems_in_order[0]
    labels_by_staff_number = {staff.staff_number: staff.part_label for staff in first_system.staves}
    part_count = max(len(system.staves) for system in systems_in_order)
    parts: list[PartIdentity] = []
    for staff_number in range(FIRST_STAFF_NUMBER, FIRST_STAFF_NUMBER + part_count):
        printed_label = labels_by_staff_number.get(staff_number)
        fallback_name = f"Part {staff_number}"
        part = PartIdentity(
            element_id=part_id_for_staff(staff_number=staff_number),
            name=printed_label or fallback_name,
        )
        parts.append(part)
    return tuple(parts)


def _staff_assignments_by_position(
    pages_in_order: Sequence[MultiStaffPage],
) -> tuple[StaffAssignment, ...]:
    """Assign the k-th staff of every system to part k."""
    staff_assignments: list[StaffAssignment] = []
    for page in pages_in_order:
        for position in staff_positions_on_page(page):
            voice = AssignedVoice(part_id=part_id_for_staff(staff_number=position.staff_number))
            staff_assignments.append(StaffAssignment(position=position, voices=(voice,)))
    return tuple(staff_assignments)


def _most_common_staff_count(systems: Sequence[PageSystem]) -> int:
    """Return the staff count most systems have; on a tie the larger one.

    A staff is more likely missed or left out than invented, so the larger count wins.
    """
    systems_per_staff_count = Counter(len(system.staves) for system in systems)
    most_systems = max(systems_per_staff_count.values())
    return max(
        staff_count
        for staff_count, system_count in systems_per_staff_count.items()
        if system_count == most_systems
    )


def _staff_count_mismatches(
    *, pages: Sequence[MultiStaffPage], expected_staff_count: int
) -> tuple[StaffCountMismatch, ...]:
    """Report every page that has a system with another staff count than expected."""
    mismatches: list[StaffCountMismatch] = []
    for page in pages:
        staff_counts = tuple(len(system.staves) for system in page.systems)
        has_unexpected_count = any(
            staff_count != expected_staff_count for staff_count in staff_counts
        )
        if has_unexpected_count:
            mismatch = StaffCountMismatch(
                page_number=page.page_number,
                expected_staff_count=expected_staff_count,
                staff_counts=staff_counts,
            )
            mismatches.append(mismatch)
    return tuple(mismatches)

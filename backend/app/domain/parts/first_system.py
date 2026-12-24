"""Match what is known per staff of the sheet's first system to the parts read from them."""

from collections.abc import Mapping

from app.domain.parts.part_assignment import (
    PartAssignment,
    StaffAssignment,
    StaffPosition,
)
from app.domain.score.basics.element_id import (
    ElementId,
)

PERFORMERS_ON_A_SHARED_STAFF = 2


def first_system_positions(part_assignment: PartAssignment) -> list[StaffPosition]:
    """The staves of the first system, read or skipped, from the top."""
    positions = [assignment.position for assignment in part_assignment.staff_assignments]
    positions.extend(part_assignment.skipped_positions)
    if not positions:
        return []
    first_system = min((p.page_number, p.system_number) for p in positions)
    return sorted(
        (p for p in positions if (p.page_number, p.system_number) == first_system),
        key=lambda p: p.staff_number,
    )


def performers_by_part[Performer](
    *,
    part_assignment: PartAssignment,
    performers_by_staff_number: Mapping[int, tuple[Performer, ...]],
) -> dict[ElementId, tuple[Performer, ...]]:
    """Who is named for each part on the first system.

    A part read from one voice of a shared staff takes that voice's performer. A part that holds
    a whole staff takes all its performers.
    """
    first_system = set(first_system_positions(part_assignment))
    found: dict[ElementId, tuple[Performer, ...]] = {}
    for assignment in part_assignment.staff_assignments:
        if assignment.position not in first_system:
            continue
        performers = performers_by_staff_number[assignment.position.staff_number]
        for part_id in {voice.part_id for voice in assignment.voices}:
            found.setdefault(
                part_id,
                _performers_of_part(part_id=part_id, assignment=assignment, performers=performers),
            )
    return found


def _performers_of_part[Performer](
    *, part_id: ElementId, assignment: StaffAssignment, performers: tuple[Performer, ...]
) -> tuple[Performer, ...]:
    """The performers of one part on one staff.

    None for a split staff with only one performer named: that would give both parts the same
    name and voice.
    """
    is_shared_with_another_part = len({voice.part_id for voice in assignment.voices}) > 1
    if not is_shared_with_another_part:
        return performers
    if len(performers) < PERFORMERS_ON_A_SHARED_STAFF:
        return ()
    read_voice_number = next(
        voice.read_voice_number for voice in assignment.voices if voice.part_id == part_id
    )
    return (performers[read_voice_number - 1],)

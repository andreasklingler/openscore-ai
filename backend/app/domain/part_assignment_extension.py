"""Extend the part assignment of a sheet by the staves of a page that was read again.

The first reading's assignment names the parts in every element id, and decisions find their
elements by id. So a page retry never assigns a staff read before anew; only the staves of the
retried page are added. See "Retrying a page" in docs/spec/modules/review.md. Pure domain code
without I/O.
"""

import re
from collections.abc import Sequence
from dataclasses import replace

from app.domain.assembly import PartIdentity
from app.domain.part_assignment import AssignedVoice, PartAssignment, StaffAssignment, StaffPosition
from app.domain.score.element_id import ElementId, element_id_from_text
from app.domain.staff_mapping import ScoreLine, staff_mapping_from_readings
from app.domain.staff_readings import StaffReading
from app.domain.voice_assignment import part_assignment_from_mapping

FALLBACK_NAME_PATTERN = re.compile(r"Part \d+")


def extended_part_assignment(
    *, first_assignment: PartAssignment, readings: Sequence[StaffReading]
) -> PartAssignment:
    """Add the staves that have no part yet, keeping every earlier staff as it is.

    A new staff takes the parts of an earlier staff on the same score line. A new staff on a
    line no earlier staff is on gets new parts, numbered after the existing ones, so no
    existing id changes.

    Args:
        first_assignment: The assignment the score was built with.
        readings: One reading per staff of every read page, earlier and new ones.

    Returns:
        The first assignment, with the new staves added.
    """
    mapping = staff_mapping_from_readings(readings)
    fresh_assignment = part_assignment_from_mapping(mapping=mapping)
    extension = _Extension(first_assignment=first_assignment, fresh_assignment=fresh_assignment)
    for line in mapping.lines:
        extension.add_line(line)
    return extension.assignment()


class _Extension:
    """Collects the staves added to the first assignment, one score line after the other."""

    def __init__(
        self, *, first_assignment: PartAssignment, fresh_assignment: PartAssignment
    ) -> None:
        self._first_assignment = first_assignment
        self._fresh_assignment = fresh_assignment
        self._first_voices_by_position = {
            assignment.position: assignment.voices
            for assignment in first_assignment.staff_assignments
        }
        self._voices_by_position = dict(self._first_voices_by_position)
        self._skipped_positions = set(first_assignment.skipped_positions)
        self._guessed_positions = set(first_assignment.guessed_positions)
        self._parts = list(first_assignment.parts)
        self._new_part_ids: dict[ElementId, ElementId] = {}

    def add_line(self, line: ScoreLine) -> None:
        """Give every staff of the line without a part the parts of an earlier one."""
        positions = [staff.position for staff in line.staves]
        self._take_printed_names(positions)
        new_positions = [position for position in positions if not self._is_known(position)]
        if not new_positions:
            return
        earlier_voices = next(
            (self._voices_by_position[p] for p in positions if p in self._voices_by_position), None
        )
        is_skipped_line = any(p in self._skipped_positions for p in positions)
        for position in new_positions:
            if earlier_voices is not None:
                self._voices_by_position[position] = earlier_voices
            elif is_skipped_line:
                self._skipped_positions.add(position)
            else:
                self._voices_by_position[position] = self._voices_of_new_parts(position)
            if position in self._fresh_assignment.guessed_positions:
                self._guessed_positions.add(position)

    def _take_printed_names(self, positions: Sequence[StaffPosition]) -> None:
        """Give a part still named `Part k` the name its line now has a label for.

        Only names change, never ids, so a retried first page can bring the printed names.
        """
        earlier_voices = [
            (position, voice)
            for position in positions
            for voice in self._first_voices_by_position.get(position, ())
        ]
        for position in positions:
            for fresh_voice in self._fresh_voices(position):
                for _, voice in earlier_voices:
                    if voice.read_voice_number == fresh_voice.read_voice_number:
                        self._rename(part_id=voice.part_id, fresh_part_id=fresh_voice.part_id)

    def _rename(self, *, part_id: ElementId, fresh_part_id: ElementId) -> None:
        fresh_name = self._fresh_part(fresh_part_id).name
        if _is_fallback_name(fresh_name):
            return
        self._parts = [
            replace(part, name=fresh_name)
            if part.element_id == part_id and _is_fallback_name(part.name)
            else part
            for part in self._parts
        ]

    def assignment(self) -> PartAssignment:
        """The first assignment with everything added so far."""
        return PartAssignment(
            parts=tuple(self._parts),
            staff_assignments=tuple(
                StaffAssignment(position=position, voices=self._voices_by_position[position])
                for position in sorted(self._voices_by_position, key=_reading_order)
            ),
            skipped_positions=frozenset(self._skipped_positions),
            guessed_positions=frozenset(self._guessed_positions),
        )

    def _is_known(self, position: StaffPosition) -> bool:
        return position in self._voices_by_position or position in self._skipped_positions

    def _voices_of_new_parts(self, position: StaffPosition) -> tuple[AssignedVoice, ...]:
        """Take the staff's voices from the fresh assignment, under unused part ids."""
        return tuple(
            replace(voice, part_id=self._new_part_id(voice.part_id))
            for voice in self._fresh_voices(position)
        )

    def _fresh_voices(self, position: StaffPosition) -> tuple[AssignedVoice, ...]:
        """The voices of a staff in the fresh assignment; none for a skipped staff."""
        return next(
            (
                assignment.voices
                for assignment in self._fresh_assignment.staff_assignments
                if assignment.position == position
            ),
            (),
        )

    def _fresh_part(self, fresh_part_id: ElementId) -> PartIdentity:
        return next(
            part for part in self._fresh_assignment.parts if part.element_id == fresh_part_id
        )

    def _new_part_id(self, fresh_part_id: ElementId) -> ElementId:
        """Add the fresh part under the next free number, once."""
        if fresh_part_id not in self._new_part_ids:
            number = len(self._parts) + 1
            part_id = element_id_from_text(f"P{number}")
            self._new_part_ids[fresh_part_id] = part_id
            self._parts.append(self._new_part(fresh_part_id=fresh_part_id, number=number))
        return self._new_part_ids[fresh_part_id]

    def _new_part(self, *, fresh_part_id: ElementId, number: int) -> PartIdentity:
        fresh_part = self._fresh_part(fresh_part_id)
        taken_names = {part.name for part in self._parts}
        name = f"Part {number}" if fresh_part.name in taken_names else fresh_part.name
        return replace(fresh_part, element_id=element_id_from_text(f"P{number}"), name=name)


def _is_fallback_name(name: str) -> bool:
    """Whether a name is the `Part k` given when no label was read."""
    return FALLBACK_NAME_PATTERN.fullmatch(name) is not None


def _reading_order(position: StaffPosition) -> tuple[int, int, int]:
    return position.page_number, position.system_number, position.staff_number

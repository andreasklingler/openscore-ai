"""Extend the part assignment of a sheet by the staves of a page that was read again.

The first reading's assignment names the parts in every element id, and decisions find their
elements by id. So a page retry never assigns a staff read before anew; only the staves of the
retried page are added. See "Retrying a page" in docs/spec/modules/review.md. Pure domain code
without I/O.
"""

import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import replace

from app.domain.parts.assignment.voice_assignment import part_assignment_from_mapping
from app.domain.parts.mapping.staff_mapping import ScoreLine, staff_mapping_from_readings
from app.domain.parts.model.part_assignment import (
    AssignedVoice,
    PartAssignment,
    StaffAssignment,
    StaffPosition,
)
from app.domain.parts.model.part_identity import PartIdentity
from app.domain.parts.model.staff_readings import StaffReading
from app.domain.score.basics.element_id import ElementId, element_id_from_text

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
        self._fresh_ids_by_part: defaultdict[ElementId, set[ElementId]] = defaultdict(set)

    def add_line(self, line: ScoreLine) -> None:
        """Give every staff of the line without a part the parts of an earlier one.

        No two staves of a system may hold the same voice of a part. The fresh lines need not
        match the first reading's, so an earlier staff whose parts are already used in the
        system is passed over, and a staff with no free one gets new parts.
        """
        positions = [staff.position for staff in line.staves]
        self._note_names(positions)
        is_skipped_line = any(p in self._skipped_positions for p in positions)
        for position in positions:
            if not self._is_known(position):
                self._add_staff(
                    position=position, line_positions=positions, is_skipped_line=is_skipped_line
                )

    def _add_staff(
        self,
        *,
        position: StaffPosition,
        line_positions: Sequence[StaffPosition],
        is_skipped_line: bool,
    ) -> None:
        earlier_voices = self._free_voices(position=position, line_positions=line_positions)
        if earlier_voices is not None:
            self._voices_by_position[position] = earlier_voices
        elif is_skipped_line:
            self._skipped_positions.add(position)
        else:
            self._voices_by_position[position] = self._voices_of_new_parts(position)
        if position in self._fresh_assignment.guessed_positions:
            self._guessed_positions.add(position)

    def _free_voices(
        self, *, position: StaffPosition, line_positions: Sequence[StaffPosition]
    ) -> tuple[AssignedVoice, ...] | None:
        """The voices of the first earlier staff on the line that are free in the system."""
        used_voice_lines = self._voice_lines_used_in_system(_system_of(position))
        for other_position in line_positions:
            voices = self._voices_by_position.get(other_position)
            if voices is None:
                continue
            is_free = used_voice_lines.isdisjoint(_voice_line_of(voice) for voice in voices)
            if is_free:
                return voices
            # Another staff of this system has the part, so this one's place is in doubt.
            self._guessed_positions.add(position)
        return None

    def _voice_lines_used_in_system(self, system: tuple[int, int]) -> set[tuple[ElementId, int]]:
        used_voice_lines: set[tuple[ElementId, int]] = set()
        for position, voices in self._voices_by_position.items():
            if _system_of(position) == system:
                used_voice_lines.update(_voice_line_of(voice) for voice in voices)
        return used_voice_lines

    def _note_names(self, positions: Sequence[StaffPosition]) -> None:
        """Remember which fresh part each earlier part's staves on this line stand for."""
        earlier_voices: list[AssignedVoice] = []
        for position in positions:
            earlier_voices.extend(self._first_voices_by_position.get(position, ()))
        for position in positions:
            for fresh_voice in self._fresh_voices(position):
                self._note_name(fresh_voice=fresh_voice, earlier_voices=earlier_voices)

    def _note_name(
        self, *, fresh_voice: AssignedVoice, earlier_voices: Sequence[AssignedVoice]
    ) -> None:
        for voice in earlier_voices:
            if voice.read_voice_number == fresh_voice.read_voice_number:
                self._fresh_ids_by_part[voice.part_id].add(fresh_voice.part_id)

    def _parts_with_printed_names(self) -> tuple[PartIdentity, ...]:
        """Give a part still named `Part k` the printed name a retried page brings for it.

        Only names change, never ids.
        """
        parts = list(self._parts)
        for index, part in enumerate(parts):
            name = self._name_for(part=part, parts=parts)
            parts[index] = replace(part, name=name)
        return tuple(parts)

    def _name_for(self, *, part: PartIdentity, parts: Sequence[PartIdentity]) -> str:
        """A part still named `Part k` takes a printed name, if it is clearly its own.

        One fresh part must stand for exactly this part, and no other part may have the name,
        so two parts never share one.
        """
        fresh_ids = self._fresh_ids_by_part.get(part.element_id, set())
        if not _is_fallback_name(part.name) or len(fresh_ids) != 1:
            return part.name
        [fresh_id] = fresh_ids
        stands_for = [ids for ids in self._fresh_ids_by_part.values() if fresh_id in ids]
        fresh_name = self._fresh_part(fresh_id).name
        is_only_part_it_stands_for = len(stands_for) == 1
        is_taken = any(other.name == fresh_name for other in parts)
        is_printed_name = not _is_fallback_name(fresh_name)
        if is_only_part_it_stands_for and is_printed_name and not is_taken:
            return fresh_name
        return part.name

    def assignment(self) -> PartAssignment:
        """The first assignment with everything added so far."""
        return PartAssignment(
            parts=self._parts_with_printed_names(),
            staff_assignments=tuple(
                StaffAssignment(position=position, voices=self._voices_by_position[position])
                for position in sorted(self._voices_by_position, key=_reading_order)
            ),
            skipped_positions=frozenset(self._skipped_positions),
            guessed_positions=frozenset(self._guessed_positions),
            survey_notice=self._first_assignment.survey_notice,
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
        is_free_label = (
            not _is_fallback_name(fresh_part.name) and fresh_part.name not in taken_names
        )
        name = fresh_part.name if is_free_label else f"Part {number}"
        return replace(fresh_part, element_id=element_id_from_text(f"P{number}"), name=name)


def _is_fallback_name(name: str) -> bool:
    """Whether a name is the `Part k` given when no label was read."""
    return FALLBACK_NAME_PATTERN.fullmatch(name) is not None


def _voice_line_of(voice: AssignedVoice) -> tuple[ElementId, int]:
    return voice.part_id, voice.voice_number_in_part


def _system_of(position: StaffPosition) -> tuple[int, int]:
    return position.page_number, position.system_number


def _reading_order(position: StaffPosition) -> tuple[int, int, int]:
    return position.page_number, position.system_number, position.staff_number

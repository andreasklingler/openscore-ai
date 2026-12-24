"""Decide which parts the score lines become, and which voice of each staff goes where.

A shared staff becomes two parts, or one joint part when the user chooses that. Braced staves
become one instrument part when a label names an instrument that a single player reads on
several staves. Part ids follow the score order.
See part assignment in docs/spec/modules/layout.md. Pure domain code without I/O.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.parts.assignment.part_plans import (
    KeyboardGroup,
    LineWithChoice,
    PartPlan,
    keyboard_plan,
    part_id,
    singer_plans,
)
from app.domain.parts.mapping.staff_mapping import StaffMapping
from app.domain.parts.model.part_assignment import (
    AssignedVoice,
    PartAssignment,
    StaffAssignment,
    StaffPosition,
)
from app.domain.parts.model.part_identity import PartIdentity
from app.domain.score.basics.instrument import GRAND_STAFF_INSTRUMENTS, Instrument
from app.domain.score.instruments.instrument_names import (
    instrument_from_label,
    instrument_key_from_label,
)
from app.domain.score.instruments.instrument_transposition import transposition_of_instrument
from app.domain.score.instruments.transposition import Transposition
from app.domain.sheet.layout import BraceGroup
from app.domain.sheet.staff_layout_choice import StaffLayoutChoice, StaffSharing


@dataclass(frozen=True, slots=True, kw_only=True)
class _BraceKey:
    """One brace of one system."""

    page_number: int
    system_number: int
    brace_group: BraceGroup


def part_assignment_from_mapping(
    *, mapping: StaffMapping, choice: StaffLayoutChoice | None = None
) -> PartAssignment:
    """Turn the mapped score lines into parts.

    Args:
        mapping: Which score line every staff belongs to.
        choice: What the user chose for the staves of the first system, if anything.

    Returns:
        The parts in score order, the voices of every staff, the skipped and the guessed
        staves.
    """
    lines = _lines_with_choices(mapping=mapping, choice=choice)
    keyboard_groups = _keyboard_groups(lines)
    plans: list[PartPlan] = []
    skipped_positions: set[StaffPosition] = set()
    grouped_line_indexes = {index for group in keyboard_groups for index in group.line_indexes}
    for line_index, line in enumerate(lines):
        if line.choice is not None and line.choice.is_skipped:
            skipped_positions.update(staff.position for staff in line.line.staves)
            continue
        next_number = len(plans) + 1
        groups_starting_here = [g for g in keyboard_groups if g.line_indexes[0] == line_index]
        if groups_starting_here:
            (group,) = groups_starting_here
            plans.append(keyboard_plan(lines=lines, group=group, number=next_number))
        elif line_index not in grouped_line_indexes:
            plans.extend(singer_plans(line=line, number=next_number))
    return _assignment_from_plans(
        plans=plans,
        skipped_positions=frozenset(skipped_positions),
        guessed_positions=mapping.guessed_positions - skipped_positions,
    )


def _lines_with_choices(
    *, mapping: StaffMapping, choice: StaffLayoutChoice | None
) -> list[LineWithChoice]:
    """Give each line the choice made for its staff in the sheet's first system."""
    choices_by_staff_number = {} if choice is None else {c.staff_number: c for c in choice.staves}
    positions = [staff.position for line in mapping.lines for staff in line.staves]
    if not positions:
        return []
    first_system = min((p.page_number, p.system_number) for p in positions)
    lines: list[LineWithChoice] = []
    for line in mapping.lines:
        chosen = [
            choices_by_staff_number.get(staff.position.staff_number)
            for staff in line.staves
            if (staff.position.page_number, staff.position.system_number) == first_system
        ]
        lines.append(LineWithChoice(line=line, choice=chosen[0] if chosen else None))
    return lines


def _keyboard_groups(lines: Sequence[LineWithChoice]) -> list[KeyboardGroup]:
    """Collect the chosen keyboard groups, then the braced ones that a label gives away."""
    chosen_numbers = sorted(
        {line.choice.keyboard_group for line in lines if line.choice and line.choice.keyboard_group}
    )
    groups: list[KeyboardGroup] = []
    for number in chosen_numbers:
        indexes = tuple(
            index
            for index, line in enumerate(lines)
            if line.choice and line.choice.keyboard_group == number and not line.choice.is_skipped
        )
        if indexes:
            instrument = _instrument_of_lines([lines[index] for index in indexes])
            groups.append(KeyboardGroup(line_indexes=indexes, instrument=instrument))
    taken_indexes = {index for group in groups for index in group.line_indexes}
    for indexes in _braced_line_indexes(lines):
        # A staff the user chose something for is not grouped on the brace alone. Keeping a
        # staff as one part is no such choice: a piano's staves are each one singer's.
        is_free = not any(i in taken_indexes or _is_taken_by_choice(lines[i]) for i in indexes)
        instrument = _instrument_of_lines([lines[index] for index in indexes])
        # Braced staves of other instruments, such as two pairs of horns, are separate players.
        if is_free and instrument in GRAND_STAFF_INSTRUMENTS:
            groups.append(KeyboardGroup(line_indexes=indexes, instrument=instrument))
            taken_indexes.update(indexes)
    return groups


def _is_taken_by_choice(line: LineWithChoice) -> bool:
    """Whether the user's choice for a staff rules out grouping it by its brace."""
    choice = line.choice
    if choice is None:
        return False
    return (
        choice.is_skipped
        or choice.is_kept_apart
        or choice.keyboard_group is not None
        or choice.sharing is not StaffSharing.JOINT
    )


def _braced_line_indexes(lines: Sequence[LineWithChoice]) -> list[tuple[int, ...]]:
    """The lines each brace joins, widest first."""
    line_indexes_by_brace: dict[_BraceKey, list[int]] = {}
    for line_index, line in enumerate(lines):
        for staff in line.line.staves:
            if staff.brace_group is None:
                continue
            brace_key = _BraceKey(
                page_number=staff.position.page_number,
                system_number=staff.position.system_number,
                brace_group=staff.brace_group,
            )
            line_indexes_by_brace.setdefault(brace_key, []).append(line_index)
    braced = {tuple(indexes) for indexes in line_indexes_by_brace.values() if len(indexes) > 1}
    return sorted(braced, key=lambda indexes: (-len(indexes), indexes))


def _instrument_of_lines(lines: Sequence[LineWithChoice]) -> Instrument | None:
    """The one instrument the labels of these lines name; None when none or several."""
    instruments = {
        instrument
        for line in lines
        for staff in line.line.staves
        if staff.part_label and (instrument := instrument_from_label(staff.part_label))
    }
    return instruments.pop() if len(instruments) == 1 else None


def _assignment_from_plans(
    *,
    plans: Sequence[PartPlan],
    skipped_positions: frozenset[StaffPosition],
    guessed_positions: frozenset[StaffPosition],
) -> PartAssignment:
    voices_by_position: dict[StaffPosition, list[AssignedVoice]] = {}
    for plan in plans:
        for voice_on_staff in plan.voices:
            voices_by_position.setdefault(voice_on_staff.position, []).append(voice_on_staff.voice)
    return PartAssignment(
        parts=tuple(
            PartIdentity(
                element_id=part_id(plan.number),
                name=plan.name,
                instrument=plan.instrument,
                transposition=_transposition_of_plan(plan),
                voice_line_types=plan.voice_line_types,
            )
            for plan in plans
        ),
        staff_assignments=tuple(
            StaffAssignment(position=position, voices=tuple(voices_by_position[position]))
            for position in sorted(voices_by_position, key=_reading_order)
        ),
        skipped_positions=skipped_positions,
        guessed_positions=guessed_positions,
    )


def _transposition_of_plan(plan: PartPlan) -> Transposition | None:
    label = plan.printed_label
    key = None if label is None else instrument_key_from_label(label)
    return transposition_of_instrument(plan.instrument, key=key)


def _reading_order(position: StaffPosition) -> tuple[int, int, int]:
    return position.page_number, position.system_number, position.staff_number

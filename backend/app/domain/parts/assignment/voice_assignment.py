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
from app.domain.sheet.staff_layout_choice import NO_STAFF_CHOICE, StaffLayoutChoice, StaffSharing


@dataclass(frozen=True, slots=True, kw_only=True)
class _BraceKey:
    """One brace of one system."""

    page_number: int
    system_number: int
    brace_group: BraceGroup


def part_assignment_from_mapping(
    *, mapping: StaffMapping, choice: StaffLayoutChoice = NO_STAFF_CHOICE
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
    skipped_positions = _positions_of_skipped_lines(lines)
    return _assignment_from_plans(
        plans=_plans_of_lines(lines),
        skipped_positions=skipped_positions,
        guessed_positions=mapping.guessed_positions - skipped_positions,
    )


def _is_skipped(line: LineWithChoice) -> bool:
    return line.choice is not None and line.choice.is_skipped


def _positions_of_skipped_lines(lines: Sequence[LineWithChoice]) -> frozenset[StaffPosition]:
    skipped_positions: set[StaffPosition] = set()
    for line in lines:
        if _is_skipped(line):
            skipped_positions.update(staff.position for staff in line.line.staves)
    return frozenset(skipped_positions)


def _plans_of_lines(lines: Sequence[LineWithChoice]) -> list[PartPlan]:
    """A keyboard group becomes one part at its top staff; other lines a part per singer."""
    keyboard_groups = _keyboard_groups(lines)
    group_by_top_line = {group.line_indexes[0]: group for group in keyboard_groups}
    grouped_line_indexes = {index for group in keyboard_groups for index in group.line_indexes}
    plans: list[PartPlan] = []
    for line_index, line in enumerate(lines):
        if _is_skipped(line):
            continue
        next_number = len(plans) + 1
        group = group_by_top_line.get(line_index)
        if group is not None:
            plans.append(keyboard_plan(lines=lines, group=group, number=next_number))
        elif line_index not in grouped_line_indexes:
            plans.extend(singer_plans(line=line, number=next_number))
    return plans


def _lines_with_choices(
    *, mapping: StaffMapping, choice: StaffLayoutChoice
) -> list[LineWithChoice]:
    """Give each line the choice made for its staff in the sheet's first system."""
    choices_by_staff_number = {c.staff_number: c for c in choice.staves}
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
    chosen_groups = _chosen_keyboard_groups(lines)
    taken_indexes = {index for group in chosen_groups for index in group.line_indexes}
    braced_groups = _braced_keyboard_groups(lines=lines, taken_indexes=taken_indexes)
    return [*chosen_groups, *braced_groups]


def _chosen_keyboard_groups(lines: Sequence[LineWithChoice]) -> list[KeyboardGroup]:
    """The groups the user chose, without the staves they skip."""
    indexes_by_group_number: dict[int, list[int]] = {}
    for index, line in enumerate(lines):
        group_number = _chosen_group_number(line)
        if group_number is not None:
            indexes_by_group_number.setdefault(group_number, []).append(index)
    return [
        _keyboard_group(lines=lines, indexes=tuple(indexes_by_group_number[number]))
        for number in sorted(indexes_by_group_number)
    ]


def _chosen_group_number(line: LineWithChoice) -> int | None:
    """The keyboard group the user put the line in; a skipped line is in none."""
    if line.choice is None or line.choice.is_skipped:
        return None
    return line.choice.keyboard_group


def _braced_keyboard_groups(
    *, lines: Sequence[LineWithChoice], taken_indexes: set[int]
) -> list[KeyboardGroup]:
    """Braced staves are one part if a label names an instrument with several staves.

    Braced staves of other instruments, such as two pairs of horns, are separate players. A
    staff belongs to one group, the widest brace first.
    """
    grouped_indexes = set(taken_indexes)
    groups: list[KeyboardGroup] = []
    for indexes in _braced_line_indexes(lines):
        group = _keyboard_group(lines=lines, indexes=indexes)
        is_free = grouped_indexes.isdisjoint(indexes) and all(
            _is_left_to_its_brace(lines[index]) for index in indexes
        )
        if is_free and group.instrument in GRAND_STAFF_INSTRUMENTS:
            groups.append(group)
            grouped_indexes.update(indexes)
    return groups


def _keyboard_group(*, lines: Sequence[LineWithChoice], indexes: tuple[int, ...]) -> KeyboardGroup:
    instrument = _instrument_of_lines([lines[index] for index in indexes])
    return KeyboardGroup(line_indexes=indexes, instrument=instrument)


def _is_left_to_its_brace(line: LineWithChoice) -> bool:
    """Whether the user's choice for a staff still allows grouping it by its brace.

    Keeping a staff as one part allows it: a piano's staves are each one singer's.
    """
    choice = line.choice
    if choice is None:
        return True
    is_one_part = choice.sharing is StaffSharing.JOINT
    has_other_wish = choice.is_skipped or choice.is_kept_apart or choice.keyboard_group is not None
    return is_one_part and not has_other_wish


def _braced_line_indexes(lines: Sequence[LineWithChoice]) -> list[tuple[int, ...]]:
    """The lines each brace joins, widest first."""
    line_indexes_by_brace: dict[_BraceKey, list[int]] = {}
    for line_index, line in enumerate(lines):
        for brace_key in _braces_of(line):
            line_indexes_by_brace.setdefault(brace_key, []).append(line_index)
    braced = {tuple(indexes) for indexes in line_indexes_by_brace.values() if len(indexes) > 1}
    return sorted(braced, key=lambda indexes: (-len(indexes), indexes))


def _braces_of(line: LineWithChoice) -> list[_BraceKey]:
    return [
        _BraceKey(
            page_number=staff.position.page_number,
            system_number=staff.position.system_number,
            brace_group=staff.brace_group,
        )
        for staff in line.line.staves
        if staff.brace_group is not None
    ]


def _instrument_of_lines(lines: Sequence[LineWithChoice]) -> Instrument | None:
    """The one instrument the labels of these lines name; None when none or several."""
    instruments: set[Instrument] = set()
    for label in _part_labels_of(lines):
        instrument = instrument_from_label(label)
        if instrument is not None:
            instruments.add(instrument)
    return instruments.pop() if len(instruments) == 1 else None


def _part_labels_of(lines: Sequence[LineWithChoice]) -> list[str]:
    labels: list[str] = []
    for line in lines:
        labels.extend(staff.part_label for staff in line.line.staves if staff.part_label)
    return labels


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

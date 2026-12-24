"""Decide which parts the score lines become, and which voice of each staff goes where.

A shared staff becomes two parts, or one joint part when the user chooses that. Braced staves
become one instrument part when a label names an instrument that a single player reads on
several staves. Part ids follow the score order.
See part assignment in docs/spec/modules/layout.md. Pure domain code without I/O.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import assert_never

from app.domain.parts.part_assignment import (
    AssignedVoice,
    PartAssignment,
    StaffAssignment,
    StaffPosition,
)
from app.domain.parts.part_identity import (
    PartIdentity,
)
from app.domain.parts.part_labels import (
    LabelSinger,
)
from app.domain.parts.staff_mapping import (
    ScoreLine,
    StaffMapping,
)
from app.domain.score.basics.element_id import (
    ElementId,
    element_id_from_text,
)
from app.domain.score.basics.instrument import (
    GRAND_STAFF_INSTRUMENTS,
    Instrument,
)
from app.domain.score.basics.signatures import (
    FIRST_STAFF_NUMBER,
)
from app.domain.score.instruments.instrument_names import (
    instrument_from_label,
    instrument_key_from_label,
)
from app.domain.score.instruments.instrument_transposition import (
    transposition_of_instrument,
)
from app.domain.score.instruments.transposition import (
    Transposition,
)
from app.domain.score.instruments.voice_type import (
    VoiceLineType,
)
from app.domain.score.model.measure import (
    FIRST_VOICE_NUMBER,
)
from app.domain.sheet.layout import (
    BraceGroup,
)
from app.domain.sheet.staff_layout_choice import (
    StaffChoice,
    StaffLayoutChoice,
    StaffSharing,
)

SINGERS_ON_A_SHARED_STAFF = 2
VOICES_READ_PER_STAFF = 2
"""A staff is read with at most two voices; a part's second staff holds voices 3 and 4."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _LineWithChoice:
    """A score line and what the user chose for it."""

    line: ScoreLine
    choice: StaffChoice | None


@dataclass(frozen=True, slots=True, kw_only=True)
class _KeyboardGroup:
    """Lines that become one instrument part, top staff first."""

    line_indexes: tuple[int, ...]
    instrument: Instrument | None


@dataclass(frozen=True, slots=True, kw_only=True)
class _VoiceOnStaff:
    """A voice read on a staff, given to a part."""

    position: StaffPosition
    voice: AssignedVoice


@dataclass(frozen=True, slots=True, kw_only=True)
class _BraceKey:
    """One brace of one system."""

    page_number: int
    system_number: int
    brace_group: BraceGroup


@dataclass(frozen=True, slots=True, kw_only=True)
class _PartPlan:
    """A part to build and the voices its staves give it.

    Attributes:
        number: The part's place in score order, counted from 1.
        name: The part name.
        voices: The voices read on the part's staves that go to the part.
        instrument: The instrument, if a label names one.
        printed_label: The label of the part's staves, which may name the instrument's key.
        voice_line_types: The singers of a joint part.
    """

    number: int
    name: str
    voices: tuple[_VoiceOnStaff, ...]
    instrument: Instrument | None = None
    printed_label: str | None = None
    voice_line_types: tuple[VoiceLineType, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class _VoiceRoute:
    """Where one voice read on a staff goes within a part."""

    read_voice_number: int
    voice_number_in_part: int
    staff_number_in_part: int = FIRST_STAFF_NUMBER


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
    plans: list[_PartPlan] = []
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
            plans.append(_keyboard_plan(lines=lines, group=group, number=next_number))
        elif line_index not in grouped_line_indexes:
            plans.extend(_singer_plans(line=line, number=next_number))
    return _assignment_from_plans(
        plans=plans,
        skipped_positions=frozenset(skipped_positions),
        guessed_positions=mapping.guessed_positions - skipped_positions,
    )


def _lines_with_choices(
    *, mapping: StaffMapping, choice: StaffLayoutChoice | None
) -> list[_LineWithChoice]:
    """Give each line the choice made for its staff in the sheet's first system."""
    choices_by_staff_number = {} if choice is None else {c.staff_number: c for c in choice.staves}
    positions = [staff.position for line in mapping.lines for staff in line.staves]
    if not positions:
        return []
    first_system = min((p.page_number, p.system_number) for p in positions)
    lines: list[_LineWithChoice] = []
    for line in mapping.lines:
        chosen = [
            choices_by_staff_number.get(staff.position.staff_number)
            for staff in line.staves
            if (staff.position.page_number, staff.position.system_number) == first_system
        ]
        lines.append(_LineWithChoice(line=line, choice=chosen[0] if chosen else None))
    return lines


def _keyboard_groups(lines: Sequence[_LineWithChoice]) -> list[_KeyboardGroup]:
    """Collect the chosen keyboard groups, then the braced ones that a label gives away."""
    chosen_numbers = sorted(
        {line.choice.keyboard_group for line in lines if line.choice and line.choice.keyboard_group}
    )
    groups: list[_KeyboardGroup] = []
    for number in chosen_numbers:
        indexes = tuple(
            index
            for index, line in enumerate(lines)
            if line.choice and line.choice.keyboard_group == number and not line.choice.is_skipped
        )
        if indexes:
            instrument = _instrument_of_lines([lines[index] for index in indexes])
            groups.append(_KeyboardGroup(line_indexes=indexes, instrument=instrument))
    taken_indexes = {index for group in groups for index in group.line_indexes}
    for indexes in _braced_line_indexes(lines):
        # A staff the user chose something for is not grouped on the brace alone. Keeping a
        # staff as one part is no such choice: a piano's staves are each one singer's.
        is_free = not any(i in taken_indexes or _is_taken_by_choice(lines[i]) for i in indexes)
        instrument = _instrument_of_lines([lines[index] for index in indexes])
        # Braced staves of other instruments, such as two pairs of horns, are separate players.
        if is_free and instrument in GRAND_STAFF_INSTRUMENTS:
            groups.append(_KeyboardGroup(line_indexes=indexes, instrument=instrument))
            taken_indexes.update(indexes)
    return groups


def _is_taken_by_choice(line: _LineWithChoice) -> bool:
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


def _braced_line_indexes(lines: Sequence[_LineWithChoice]) -> list[tuple[int, ...]]:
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


def _instrument_of_lines(lines: Sequence[_LineWithChoice]) -> Instrument | None:
    """The one instrument the labels of these lines name; None when none or several."""
    instruments = {
        instrument
        for line in lines
        for staff in line.line.staves
        if staff.part_label and (instrument := instrument_from_label(staff.part_label))
    }
    return instruments.pop() if len(instruments) == 1 else None


def _printed_label(line: ScoreLine) -> str | None:
    """The label the line is named after."""
    return None if line.label is None else line.label.printed


def _keyboard_plan(
    *, lines: Sequence[_LineWithChoice], group: _KeyboardGroup, number: int
) -> _PartPlan:
    voices: list[_VoiceOnStaff] = []
    for staff_offset, line_index in enumerate(group.line_indexes):
        routes = tuple(
            _VoiceRoute(
                read_voice_number=read_voice,
                voice_number_in_part=staff_offset * VOICES_READ_PER_STAFF + read_voice,
                staff_number_in_part=staff_offset + 1,
            )
            for read_voice in range(FIRST_VOICE_NUMBER, VOICES_READ_PER_STAFF + 1)
        )
        voices.extend(
            _voices_of_line(line=lines[line_index].line, part_number=number, routes=routes)
        )
    group_lines = [lines[index].line for index in group.line_indexes]
    labels = [label for line in group_lines if (label := _printed_label(line))]
    return _PartPlan(
        number=number,
        name=labels[0] if labels else _fallback_name(number),
        voices=tuple(voices),
        instrument=group.instrument,
        printed_label=labels[0] if labels else None,
    )


def _singer_plans(*, line: _LineWithChoice, number: int) -> list[_PartPlan]:
    """One part for a staff of one singer, one or two for a shared staff."""
    sharing = _sharing_of(line)
    match sharing:
        case None:
            return [_plain_plan(line=line.line, number=number)]
        case StaffSharing.JOINT:
            return [_joint_plan(line=line.line, number=number)]
        case StaffSharing.SPLIT:
            return _split_plans(line=line.line, number=number)
        case _:
            assert_never(sharing)


def _sharing_of(line: _LineWithChoice) -> StaffSharing | None:
    """Return how a line is shared, None for a line of one singer.

    The user's choice wins. Else a staff is shared when its label names two singers, or when
    most of its measures with notes hold two voices; the parts are then split. Two players of
    an instrument, such as `Hörner 1.2`, stay one part.
    """
    if line.choice is not None and line.choice.sharing is not None:
        return line.choice.sharing
    if len(_singers_of(line.line)) == SINGERS_ON_A_SHARED_STAFF:
        return StaffSharing.SPLIT
    with_notes = sum(staff.measures_with_notes_count for staff in line.line.staves)
    with_two_voices = sum(staff.two_voice_measure_count for staff in line.line.staves)
    if with_two_voices * 2 <= with_notes:
        return None
    return StaffSharing.SPLIT if _instrument_of_line(line.line) is None else StaffSharing.JOINT


def _singers_of(line: ScoreLine) -> tuple[LabelSinger, ...]:
    return () if line.label is None else line.label.singers


def _fallback_name(number: int) -> str:
    return f"Part {number}"


def _instrument_of_line(line: ScoreLine) -> Instrument | None:
    label = _printed_label(line)
    return None if label is None else instrument_from_label(label)


def _routes_keeping_voice_numbers() -> tuple[_VoiceRoute, ...]:
    """Each voice read on the staff stays that voice of the part."""
    return tuple(
        _VoiceRoute(read_voice_number=voice, voice_number_in_part=voice)
        for voice in range(FIRST_VOICE_NUMBER, VOICES_READ_PER_STAFF + 1)
    )


def _plain_plan(*, line: ScoreLine, number: int) -> _PartPlan:
    routes = _routes_keeping_voice_numbers()
    label = _printed_label(line)
    return _PartPlan(
        number=number,
        name=label or _fallback_name(number),
        voices=_voices_of_line(line=line, part_number=number, routes=routes),
        instrument=_instrument_of_line(line),
        printed_label=label,
    )


def _joint_plan(*, line: ScoreLine, number: int) -> _PartPlan:
    routes = _routes_keeping_voice_numbers()
    singers = _singers_of(line)
    name = _printed_label(line) or _fallback_name(number)
    voice_line_types: tuple[VoiceLineType, ...] = ()
    if len(singers) == SINGERS_ON_A_SHARED_STAFF:
        name = "/".join(singer.printed_name.removesuffix(".") for singer in singers)
        voice_line_types = tuple(
            VoiceLineType(voice_number=voice_number, voice_type=singer.voice_type)
            for voice_number, singer in enumerate(singers, start=1)
        )
    return _PartPlan(
        number=number,
        name=name,
        voices=_voices_of_line(line=line, part_number=number, routes=routes),
        instrument=None if voice_line_types else _instrument_of_line(line),
        printed_label=_printed_label(line),
        voice_line_types=voice_line_types,
    )


def _split_plans(*, line: ScoreLine, number: int) -> list[_PartPlan]:
    """Make the upper and the lower voice of a shared staff a part each."""
    singers = _singers_of(line)
    label = _printed_label(line)
    plans: list[_PartPlan] = []
    for voice_offset in range(SINGERS_ON_A_SHARED_STAFF):
        part_number = number + voice_offset
        if len(singers) == SINGERS_ON_A_SHARED_STAFF:
            name = singers[voice_offset].printed_name
        elif label is not None:
            name = f"{label} {voice_offset + 1}"
        else:
            name = _fallback_name(part_number)
        route = _VoiceRoute(
            read_voice_number=voice_offset + 1, voice_number_in_part=FIRST_VOICE_NUMBER
        )
        plan = _PartPlan(
            number=part_number,
            name=name,
            voices=_voices_of_line(line=line, part_number=part_number, routes=(route,)),
            instrument=_instrument_of_line(line),
            printed_label=label,
        )
        plans.append(plan)
    return plans


def _part_id(number: int) -> ElementId:
    return element_id_from_text(f"P{number}")


def _voices_of_line(
    *, line: ScoreLine, part_number: int, routes: Sequence[_VoiceRoute]
) -> tuple[_VoiceOnStaff, ...]:
    """Route the voices of every staff on a line into a part."""
    return tuple(
        _VoiceOnStaff(
            position=staff.position,
            voice=AssignedVoice(
                part_id=_part_id(part_number),
                staff_number_in_part=route.staff_number_in_part,
                read_voice_number=route.read_voice_number,
                voice_number_in_part=route.voice_number_in_part,
            ),
        )
        for staff in line.staves
        for route in routes
    )


def _assignment_from_plans(
    *,
    plans: Sequence[_PartPlan],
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
                element_id=_part_id(plan.number),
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


def _transposition_of_plan(plan: _PartPlan) -> Transposition | None:
    label = plan.printed_label
    key = None if label is None else instrument_key_from_label(label)
    return transposition_of_instrument(plan.instrument, key=key)


def _reading_order(position: StaffPosition) -> tuple[int, int, int]:
    return position.page_number, position.system_number, position.staff_number

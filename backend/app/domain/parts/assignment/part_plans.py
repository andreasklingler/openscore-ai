"""Plan the parts that the score lines become and which voice of each staff goes into them."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import assert_never

from app.domain.parts.mapping.staff_mapping import ScoreLine
from app.domain.parts.model.part_assignment import AssignedVoice, StaffPosition
from app.domain.parts.model.part_labels import LabelSinger
from app.domain.score.basics.element_id import ElementId, element_id_from_text
from app.domain.score.basics.instrument import Instrument
from app.domain.score.basics.signatures import FIRST_STAFF_NUMBER
from app.domain.score.instruments.instrument_names import instrument_from_label
from app.domain.score.instruments.voice_type import VoiceLineType
from app.domain.score.model.measure import FIRST_VOICE_NUMBER
from app.domain.sheet.staff_layout_choice import StaffChoice, StaffSharing

SINGERS_ON_A_SHARED_STAFF = 2

VOICES_READ_PER_STAFF = 2
"""A staff is read with at most two voices; a part's second staff holds voices 3 and 4."""


@dataclass(frozen=True, slots=True, kw_only=True)
class LineWithChoice:
    """A score line and what the user chose for it."""

    line: ScoreLine
    choice: StaffChoice | None


@dataclass(frozen=True, slots=True, kw_only=True)
class KeyboardGroup:
    """Lines that become one instrument part, top staff first."""

    line_indexes: tuple[int, ...]
    instrument: Instrument | None


@dataclass(frozen=True, slots=True, kw_only=True)
class _VoiceOnStaff:
    """A voice read on a staff, given to a part."""

    position: StaffPosition
    voice: AssignedVoice


@dataclass(frozen=True, slots=True, kw_only=True)
class PartPlan:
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


def _printed_label(line: ScoreLine) -> str | None:
    """The label the line is named after."""
    return None if line.label is None else line.label.printed


def keyboard_plan(
    *, lines: Sequence[LineWithChoice], group: KeyboardGroup, number: int
) -> PartPlan:
    """Plan the one part a keyboard player's staves become."""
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
    return PartPlan(
        number=number,
        name=labels[0] if labels else _fallback_name(number),
        voices=tuple(voices),
        instrument=group.instrument,
        printed_label=labels[0] if labels else None,
    )


def singer_plans(*, line: LineWithChoice, number: int) -> list[PartPlan]:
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


def _sharing_of(line: LineWithChoice) -> StaffSharing | None:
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


def _plain_plan(*, line: ScoreLine, number: int) -> PartPlan:
    routes = _routes_keeping_voice_numbers()
    label = _printed_label(line)
    return PartPlan(
        number=number,
        name=label or _fallback_name(number),
        voices=_voices_of_line(line=line, part_number=number, routes=routes),
        instrument=_instrument_of_line(line),
        printed_label=label,
    )


def _joint_plan(*, line: ScoreLine, number: int) -> PartPlan:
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
    return PartPlan(
        number=number,
        name=name,
        voices=_voices_of_line(line=line, part_number=number, routes=routes),
        instrument=None if voice_line_types else _instrument_of_line(line),
        printed_label=_printed_label(line),
        voice_line_types=voice_line_types,
    )


def _split_plans(*, line: ScoreLine, number: int) -> list[PartPlan]:
    """Make the upper and the lower voice of a shared staff a part each."""
    singers = _singers_of(line)
    label = _printed_label(line)
    plans: list[PartPlan] = []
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
        plan = PartPlan(
            number=part_number,
            name=name,
            voices=_voices_of_line(line=line, part_number=part_number, routes=(route,)),
            instrument=_instrument_of_line(line),
            printed_label=label,
        )
        plans.append(plan)
    return plans


def part_id(number: int) -> ElementId:
    """Return the id of the part with this number, such as `P1`."""
    return element_id_from_text(f"P{number}")


def _voices_of_line(
    *, line: ScoreLine, part_number: int, routes: Sequence[_VoiceRoute]
) -> tuple[_VoiceOnStaff, ...]:
    """Route the voices of every staff on a line into a part."""
    return tuple(
        _VoiceOnStaff(
            position=staff.position,
            voice=AssignedVoice(
                part_id=part_id(part_number),
                staff_number_in_part=route.staff_number_in_part,
                read_voice_number=route.read_voice_number,
                voice_number_in_part=route.voice_number_in_part,
            ),
        )
        for staff in line.staves
        for route in routes
    )

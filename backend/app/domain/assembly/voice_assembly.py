"""Assembly of voices into parts: build the v3 score from staves that hold several voices.

The part assignment says which part and voice line each voice of a staff belongs to. Assembly
takes each part's voices out of the pages, one measure per column, and joins the pages with
`assemble_part_from_pages`. A measure with one voice on a split shared staff is sung by both
parts; a part that a system leaves out rests there. See assembly of voices into parts in
docs/spec/modules/transcription.md. Pure domain code without I/O.
"""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import chain
from typing import assert_never

from app.domain.assembly.part_assembly import NoMeasuresToAssembleError, assemble_part_from_pages
from app.domain.assembly.part_measures import left_out_measure, merged_measure
from app.domain.assembly.part_staff_voices import PartStaff
from app.domain.assembly.score_metadata import score_metadata_from_page_output
from app.domain.parts.model.part_assignment import AssignedVoice, PartAssignment, StaffPosition
from app.domain.parts.model.part_identity import PartIdentity
from app.domain.score.basics.element_id import ElementId
from app.domain.score.model.score import Part, Score
from app.domain.shared.validation import InvalidDomainValueError
from app.domain.sheet.pages import (
    FailedPage,
    MultiStaffPage,
    PageMeasure,
    PageStaff,
    PageSystem,
    TranscribedPage,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class _PartInAssignment:
    """A part and what the assignment says about its staves.

    Attributes:
        identity: The part, with `shares_staff_with` set for a split pair.
        voices_by_position: Per staff of the part, its voices there.
        split_positions: The staves it shares with another part.
        rest_voices_by_staff: Per staff of the part, its lowest voice number there.
    """

    identity: PartIdentity
    voices_by_position: Mapping[StaffPosition, tuple[AssignedVoice, ...]]
    split_positions: frozenset[StaffPosition]
    rest_voices_by_staff: Mapping[int, int]


@dataclass(frozen=True, slots=True, kw_only=True)
class _PlacedStaff:
    """A read staff and its place on the sheet."""

    position: StaffPosition
    staff: PageStaff


def assemble_score_from_voiced_pages(
    *, pages: Sequence[MultiStaffPage | FailedPage], part_assignment: PartAssignment
) -> Score:
    """Join the read pages of one sheet into a `Score` with the assigned parts.

    Args:
        pages: Every page of the sheet, read or failed, in any order. In read pages every staff
            stands for itself; the ids of parts and voice lines are given here.
        part_assignment: The parts and the voices of every staff that is not skipped.

    Returns:
        The score, with the title, composer and date printed on the pages.

    Raises:
        InvalidDomainValueError: If a staff is neither assigned nor skipped, a voice with
            events is assigned to no part, two pages have the same page number, or an element id
            occurs twice.
        NoMeasuresToAssembleError: If there is no part or no measure.
    """
    read_pages = [page for page in pages if isinstance(page, MultiStaffPage)]
    _require_every_voice_has_a_part(read_pages=read_pages, part_assignment=part_assignment)
    if not part_assignment.parts:
        message = "the sheet has no part"
        raise NoMeasuresToAssembleError(message)
    parts = tuple(
        _assemble_voiced_part(
            pages=pages,
            part=_part_in_assignment(identity=identity, part_assignment=part_assignment),
        )
        for identity in part_assignment.parts
    )
    metadata = score_metadata_from_page_output(read_pages)
    return Score(
        title=metadata.title,
        composer=metadata.composer,
        date_text=metadata.date_text,
        parts=parts,
    )


def _require_every_voice_has_a_part(
    *, read_pages: Sequence[MultiStaffPage], part_assignment: PartAssignment
) -> None:
    """Check that no read notes would be lost: every staff and sung voice is accounted for."""
    assigned_voice_numbers = {
        assignment.position: {voice.read_voice_number for voice in assignment.voices}
        for assignment in part_assignment.staff_assignments
    }
    for placed in _placed_staves(read_pages):
        position = placed.position
        if position in part_assignment.skipped_positions:
            continue
        if position not in assigned_voice_numbers:
            message = f"no part is assigned to {position}"
            raise InvalidDomainValueError(message)
        unassigned = _sung_voice_numbers(placed.staff) - assigned_voice_numbers[position]
        if unassigned:
            message = f"voice {min(unassigned)} of {position} is assigned to no part"
            raise InvalidDomainValueError(message)


def _placed_staves(read_pages: Sequence[MultiStaffPage]) -> Iterator[_PlacedStaff]:
    """Every staff of the pages with its place on the sheet."""
    for page in read_pages:
        for system in page.systems:
            yield from _placed_staves_of_system(system=system, page_number=page.page_number)


def _placed_staves_of_system(*, system: PageSystem, page_number: int) -> list[_PlacedStaff]:
    return [
        _PlacedStaff(
            position=StaffPosition(
                page_number=page_number,
                system_number=system.system_number,
                staff_number=staff.staff_number,
            ),
            staff=staff,
        )
        for staff in system.staves
    ]


def _sung_voice_numbers(staff: PageStaff) -> set[int]:
    return {
        voice.voice_number for measure in staff.measures for voice in measure.voices if voice.events
    }


def _part_in_assignment(
    *, identity: PartIdentity, part_assignment: PartAssignment
) -> _PartInAssignment:
    """Collect the part's staves, and find the part it shares a split staff with."""
    voices_by_position: dict[StaffPosition, tuple[AssignedVoice, ...]] = {}
    partner_ids_by_position: dict[StaffPosition, list[ElementId]] = {}
    for assignment in part_assignment.staff_assignments:
        own_voices = tuple(
            voice for voice in assignment.voices if voice.part_id == identity.element_id
        )
        if not own_voices:
            continue
        voices_by_position[assignment.position] = own_voices
        other_ids = [
            voice.part_id for voice in assignment.voices if voice.part_id != identity.element_id
        ]
        if other_ids:
            partner_ids_by_position[assignment.position] = other_ids
    partner_ids = list(chain.from_iterable(partner_ids_by_position.values()))
    partner_id = partner_ids[0] if partner_ids else None
    return _PartInAssignment(
        identity=replace(identity, shares_staff_with=partner_id),
        voices_by_position=voices_by_position,
        split_positions=frozenset(partner_ids_by_position),
        rest_voices_by_staff=_lowest_voice_by_staff(voices_by_position),
    )


def _lowest_voice_by_staff(
    voices_by_position: Mapping[StaffPosition, tuple[AssignedVoice, ...]],
) -> dict[int, int]:
    """A resting part's rest goes into the lowest voice number of each of its staves."""
    lowest_voice_by_staff: dict[int, int] = {}
    for voice in chain.from_iterable(voices_by_position.values()):
        staff_number = voice.staff_number_in_part
        lowest = lowest_voice_by_staff.get(staff_number, voice.voice_number_in_part)
        lowest_voice_by_staff[staff_number] = min(lowest, voice.voice_number_in_part)
    return lowest_voice_by_staff


def _assemble_voiced_part(
    *, pages: Sequence[MultiStaffPage | FailedPage], part: _PartInAssignment
) -> Part:
    pages_of_part = [_page_of_part(page=page, part=part) for page in pages]
    return assemble_part_from_pages(pages=pages_of_part, part_identity=part.identity)


def _page_of_part(
    *, page: MultiStaffPage | FailedPage, part: _PartInAssignment
) -> TranscribedPage | FailedPage:
    """The page as it looks for one part: only that part's measures."""
    match page:
        case FailedPage():
            return page
        case MultiStaffPage():
            measures: list[PageMeasure] = []
            for system in page.systems:
                measures.extend(
                    _part_measures_in_system(system=system, page_number=page.page_number, part=part)
                )
            return TranscribedPage(page_number=page.page_number, measures=tuple(measures))
        case _:
            assert_never(page)


def _part_measures_in_system(
    *, system: PageSystem, page_number: int, part: _PartInAssignment
) -> list[PageMeasure]:
    """Build the part's measure for every column of a system."""
    part_staves = _staves_of_part(system=system, page_number=page_number, part=part)
    measures_by_column = zip(*(staff.measures for staff in system.staves), strict=True)
    part_measures: list[PageMeasure] = []
    for column_index, column in enumerate(measures_by_column):
        if part_staves:
            measure = merged_measure(
                part_staves=part_staves,
                column_index=column_index,
                part_id=part.identity.element_id,
            )
        else:
            measure = left_out_measure(
                column=column,
                part_id=part.identity.element_id,
                voices_by_staff=part.rest_voices_by_staff,
            )
        part_measures.append(measure)
    return part_measures


def _staves_of_part(
    *, system: PageSystem, page_number: int, part: _PartInAssignment
) -> list[PartStaff]:
    """The staves of the system that the part is written on."""
    part_staves: list[PartStaff] = []
    for placed in _placed_staves_of_system(system=system, page_number=page_number):
        voices = part.voices_by_position.get(placed.position)
        if voices is None:
            continue
        is_split = placed.position in part.split_positions
        part_staves.append(
            PartStaff(measures=placed.staff.measures, voices=voices, is_split=is_split)
        )
    return part_staves

"""Assembly of voices into parts: build the v3 score from staves that hold several voices.

The part assignment says which part and voice line each voice of a staff belongs to. Assembly
takes each part's voices out of the pages, one measure per column, and joins the pages with
`assemble_part_from_pages`. A measure with one voice on a split shared staff is sung by both
parts; a part that a system leaves out rests there. See assembly with several parts in
docs/spec/modules/transcription.md. Pure domain code without I/O.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import assert_never

from app.domain.assembly import NoMeasuresToAssembleError, PartIdentity, assemble_part_from_pages
from app.domain.measure_columns import RestingMeasure, resting_page_measure
from app.domain.multi_part_assembly import score_metadata_from_page_output
from app.domain.pages import (
    FailedPage,
    MultiStaffPage,
    PageMeasure,
    PageSystem,
    TranscribedPage,
)
from app.domain.part_assignment import AssignedVoice, PartAssignment, StaffPosition
from app.domain.score.element_id import ElementId, element_id_from_text
from app.domain.score.events import Chord, Event, Note, Rest
from app.domain.score.measure import Voice
from app.domain.score.provenance import Provenance, ProvenanceOrigin, bounding_box_around
from app.domain.score.score import Part, Score
from app.domain.score.signatures import KeySignature, StaffClef, TimeSignature
from app.domain.validation import InvalidDomainValueError

IMPLIED_REST_CONFIDENCE = 1.0
"""A left-out part rests for sure, so review has nothing to ask about it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _PartStaff:
    """A staff of a system that a part is written on.

    Attributes:
        measures: The staff's measures, one per column of the system.
        voices: The staff's voices that belong to the part.
        is_split: Whether the staff's other voice belongs to another part.
    """

    measures: tuple[PageMeasure, ...]
    voices: tuple[AssignedVoice, ...]
    is_split: bool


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


def assemble_score_from_voiced_pages(
    *, pages: Sequence[MultiStaffPage | FailedPage], part_assignment: PartAssignment
) -> Score:
    """Join the read pages of one sheet into a `Score` with the assigned parts.

    Args:
        pages: Every page of the sheet, read or failed, in any order. Read pages come from the
            conversion with the same assignment.
        part_assignment: The parts and the voices of every staff that is not skipped.

    Returns:
        The score, with the title, composer and date printed on the pages.

    Raises:
        InvalidDomainValueError: If a staff is neither assigned nor skipped, two pages have the
            same page number, or an element id occurs twice.
        NoMeasuresToAssembleError: If there is no part or no measure.
    """
    read_pages = [page for page in pages if isinstance(page, MultiStaffPage)]
    _require_every_staff_is_assigned_or_skipped(
        read_pages=read_pages, part_assignment=part_assignment
    )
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


def _require_every_staff_is_assigned_or_skipped(
    *, read_pages: Sequence[MultiStaffPage], part_assignment: PartAssignment
) -> None:
    known_positions = {assignment.position for assignment in part_assignment.staff_assignments}
    known_positions.update(part_assignment.skipped_positions)
    for page in read_pages:
        for system in page.systems:
            for staff in system.staves:
                position = StaffPosition(
                    page_number=page.page_number,
                    system_number=system.system_number,
                    staff_number=staff.staff_number,
                )
                if position not in known_positions:
                    message = f"no part is assigned to {position}"
                    raise InvalidDomainValueError(message)


def _part_in_assignment(
    *, identity: PartIdentity, part_assignment: PartAssignment
) -> _PartInAssignment:
    """Collect the part's staves, and find the part it shares a split staff with."""
    voices_by_position: dict[StaffPosition, tuple[AssignedVoice, ...]] = {}
    split_positions: set[StaffPosition] = set()
    partner_ids: list[ElementId] = []
    rest_voices_by_staff: dict[int, int] = {}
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
            split_positions.add(assignment.position)
            partner_ids.extend(other_ids)
        for voice in own_voices:
            staff_number = voice.staff_number_in_part
            lowest = rest_voices_by_staff.get(staff_number, voice.voice_number_in_part)
            rest_voices_by_staff[staff_number] = min(lowest, voice.voice_number_in_part)
    partner_id = partner_ids[0] if partner_ids else None
    return _PartInAssignment(
        identity=replace(identity, shares_staff_with=partner_id),
        voices_by_position=voices_by_position,
        split_positions=frozenset(split_positions),
        rest_voices_by_staff=rest_voices_by_staff,
    )


def _assemble_voiced_part(
    *, pages: Sequence[MultiStaffPage | FailedPage], part: _PartInAssignment
) -> Part:
    pages_of_part: list[TranscribedPage | FailedPage] = []
    for page in pages:
        match page:
            case FailedPage():
                pages_of_part.append(page)
            case MultiStaffPage():
                measures = tuple(
                    measure
                    for system in page.systems
                    for measure in _part_measures_in_system(
                        system=system, page_number=page.page_number, part=part
                    )
                )
                pages_of_part.append(
                    TranscribedPage(page_number=page.page_number, measures=measures)
                )
            case _:
                assert_never(page)
    return assemble_part_from_pages(pages=pages_of_part, part_identity=part.identity)


def _part_measures_in_system(
    *, system: PageSystem, page_number: int, part: _PartInAssignment
) -> list[PageMeasure]:
    """Build the part's measure for every column of a system."""
    part_staves: list[_PartStaff] = []
    for staff in system.staves:
        position = StaffPosition(
            page_number=page_number,
            system_number=system.system_number,
            staff_number=staff.staff_number,
        )
        voices = part.voices_by_position.get(position)
        if voices is not None:
            part_staff = _PartStaff(
                measures=staff.measures,
                voices=voices,
                is_split=position in part.split_positions,
            )
            part_staves.append(part_staff)
    measures_by_column = zip(*(staff.measures for staff in system.staves), strict=True)
    part_measures: list[PageMeasure] = []
    for column_index, column in enumerate(measures_by_column):
        if part_staves:
            measure = _merged_measure(part_staves=part_staves, column_index=column_index, part=part)
        else:
            measure = _left_out_measure(column=column, part=part)
        part_measures.append(measure)
    return part_measures


def _left_out_measure(*, column: Sequence[PageMeasure], part: _PartInAssignment) -> PageMeasure:
    """A rest where the system shows no staff of the part, boxed around the whole column.

    It takes over the signatures printed in the column, which hold for the resting part too.
    """
    first_provenance = column[0].provenance
    provenance = Provenance(
        page_number=first_provenance.page_number,
        bounding_box=bounding_box_around([measure.provenance.bounding_box for measure in column]),
        confidence=IMPLIED_REST_CONFIDENCE,
        system_number=first_provenance.system_number,
        origin=ProvenanceOrigin.IMPLIED_BY_LAYOUT,
    )
    measure_id = _id_in_part(element_id=column[0].element_id, part_id=part.identity.element_id)
    resting_measure = RestingMeasure(
        element_id=measure_id,
        provenance=provenance,
        printed_time_signature=_first_time_signature(column),
        printed_key_signature=_first_key_signature(column),
    )
    return resting_page_measure(
        resting_measure=resting_measure, voices_by_staff=part.rest_voices_by_staff
    )


def _first_time_signature(measures: Sequence[PageMeasure]) -> TimeSignature | None:
    return next(
        (measure.printed_time_signature for measure in measures if measure.printed_time_signature),
        None,
    )


def _first_key_signature(measures: Sequence[PageMeasure]) -> KeySignature | None:
    return next(
        (measure.printed_key_signature for measure in measures if measure.printed_key_signature),
        None,
    )


def _merged_measure(
    *, part_staves: Sequence[_PartStaff], column_index: int, part: _PartInAssignment
) -> PageMeasure:
    """Put the part's voices and clefs of its staves into one measure."""
    measures = [staff.measures[column_index] for staff in part_staves]
    part_id = part.identity.element_id
    voices: list[Voice] = []
    printed_clefs: list[StaffClef] = []
    for staff, measure in zip(part_staves, measures, strict=True):
        voices.extend(_part_voices(staff=staff, measure=measure, part_id=part_id))
        staff_number = staff.voices[0].staff_number_in_part
        printed_clefs.extend(
            replace(clef, staff_number=staff_number) for clef in measure.printed_clefs
        )
    if not voices:
        first_voice = part_staves[0].voices[0]
        voices.append(
            Voice(
                voice_number=first_voice.voice_number_in_part,
                staff_number=first_voice.staff_number_in_part,
                events=(),
            )
        )
    return PageMeasure(
        element_id=_id_in_part(element_id=measures[0].element_id, part_id=part_id),
        printed_number=next(
            (measure.printed_number for measure in measures if measure.printed_number), None
        ),
        printed_time_signature=_first_time_signature(measures),
        printed_key_signature=_first_key_signature(measures),
        printed_clefs=tuple(printed_clefs),
        voices=tuple(voices),
        provenance=_merged_provenance([measure.provenance for measure in measures]),
    )


def _part_voices(*, staff: _PartStaff, measure: PageMeasure, part_id: ElementId) -> list[Voice]:
    """Take the part's voices of one staff's measure, under the part's voice and staff numbers.

    On a split staff, the only voice with events is sung by both parts.
    """
    sung_voices = [voice for voice in measure.voices if voice.events]
    voices_by_read_number = {voice.voice_number: voice for voice in measure.voices}
    part_voices: list[Voice] = []
    for assigned_voice in staff.voices:
        is_unison = staff.is_split and len(sung_voices) == 1
        source = (
            sung_voices[0]
            if is_unison
            else voices_by_read_number.get(assigned_voice.read_voice_number)
        )
        if source is None:
            continue
        voice = Voice(
            voice_number=assigned_voice.voice_number_in_part,
            staff_number=assigned_voice.staff_number_in_part,
            events=tuple(_event_in_part(event=event, part_id=part_id) for event in source.events),
        )
        part_voices.append(voice)
    return part_voices


def _id_in_part(*, element_id: ElementId, part_id: ElementId) -> ElementId:
    """The same place in another part: `P1-pg3-m5` becomes `P2-pg3-m5`."""
    _, place = element_id.split("-", maxsplit=1)
    return element_id_from_text(f"{part_id}-{place}")


def _event_in_part(*, event: Event, part_id: ElementId) -> Event:
    """Give an event, or each note of a chord, the ids of a part; a copy gets its own ids."""
    match event:
        case Note() | Rest():
            return replace(
                event, element_id=_id_in_part(element_id=event.element_id, part_id=part_id)
            )
        case Chord():
            notes = tuple(
                replace(note, element_id=_id_in_part(element_id=note.element_id, part_id=part_id))
                for note in event.notes
            )
            return Chord(notes=notes)
        case _:
            assert_never(event)


def _merged_provenance(provenances: Sequence[Provenance]) -> Provenance:
    """One place for a measure on several staves; read if any of them was read."""
    if len(provenances) == 1:
        return provenances[0]
    origins = {provenance.origin for provenance in provenances}
    origin = ProvenanceOrigin.READ if ProvenanceOrigin.READ in origins else provenances[0].origin
    return replace(
        provenances[0],
        bounding_box=bounding_box_around([provenance.bounding_box for provenance in provenances]),
        confidence=min(provenance.confidence for provenance in provenances),
        origin=origin,
    )

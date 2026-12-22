"""Assembly of voices into parts: build the v3 score from staves that hold several voices.

The part assignment says which part and voice line each voice of a staff belongs to. Assembly
takes each part's voices out of the pages, one measure per column, and joins the pages with
`assemble_part_from_pages`. A measure with one voice on a split shared staff is sung by both
parts; a part that a system leaves out rests there. See assembly of voices into parts in
docs/spec/modules/transcription.md. Pure domain code without I/O.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import assert_never

from app.domain.assembly import NoMeasuresToAssembleError, PartIdentity, assemble_part_from_pages
from app.domain.measure_columns import RestingMeasure, resting_page_measure
from app.domain.pages import (
    FailedPage,
    MultiStaffPage,
    PageMeasure,
    PageStaff,
    PageSystem,
    SpannerEnd,
    TranscribedPage,
)
from app.domain.part_assignment import AssignedVoice, PartAssignment, StaffPosition
from app.domain.score.directions import Direction
from app.domain.score.element_id import (
    ElementId,
    element_id_in_part,
    event_id_on_voice_line,
)
from app.domain.score.events import Chord, Event, Note, Rest
from app.domain.score.measure import Voice
from app.domain.score.provenance import Provenance, ProvenanceOrigin, bounding_box_around
from app.domain.score.score import Part, Score
from app.domain.score.signatures import KeySignature, StaffClef, TimeSignature
from app.domain.score_metadata import score_metadata_from_page_output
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
    for page in read_pages:
        for system in page.systems:
            for staff in system.staves:
                position = StaffPosition(
                    page_number=page.page_number,
                    system_number=system.system_number,
                    staff_number=staff.staff_number,
                )
                if position in part_assignment.skipped_positions:
                    continue
                if position not in assigned_voice_numbers:
                    message = f"no part is assigned to {position}"
                    raise InvalidDomainValueError(message)
                unassigned = _sung_voice_numbers(staff) - assigned_voice_numbers[position]
                if unassigned:
                    message = f"voice {min(unassigned)} of {position} is assigned to no part"
                    raise InvalidDomainValueError(message)


def _sung_voice_numbers(staff: PageStaff) -> set[int]:
    return {
        voice.voice_number for measure in staff.measures for voice in measure.voices if voice.events
    }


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
    measure_id = element_id_in_part(
        element_id=column[0].element_id, part_id=part.identity.element_id
    )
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
    directions: list[Direction] = []
    spanner_ends: list[SpannerEnd] = []
    for staff, measure in zip(part_staves, measures, strict=True):
        voices.extend(_part_voices(staff=staff, measure=measure, part_id=part_id))
        spanner_ends.extend(_part_spanner_ends(staff=staff, measure=measure))
        staff_number = staff.voices[0].staff_number_in_part
        printed_clefs.extend(
            replace(clef, staff_number=staff_number) for clef in measure.printed_clefs
        )
        directions.extend(
            _direction_on_staff(direction=direction, staff_number=staff_number)
            for direction in measure.directions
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
        element_id=element_id_in_part(element_id=measures[0].element_id, part_id=part_id),
        printed_number=next(
            (measure.printed_number for measure in measures if measure.printed_number), None
        ),
        printed_time_signature=_first_time_signature(measures),
        printed_key_signature=_first_key_signature(measures),
        printed_clefs=tuple(printed_clefs),
        voices=tuple(voices),
        directions=tuple(directions),
        spanner_ends=tuple(spanner_ends),
        provenance=_merged_provenance([measure.provenance for measure in measures]),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _VoiceSource:
    """The read voice that one of the part's voices on a staff takes its events from."""

    read_voice: Voice
    assigned_voice: AssignedVoice


def _voice_sources(*, staff: _PartStaff, measure: PageMeasure) -> list[_VoiceSource]:
    """Choose the read voice of each of the part's voices on one staff's measure.

    On a split staff, the only voice with events is sung by both parts.
    """
    sung_voices = [voice for voice in measure.voices if voice.events]
    voices_by_read_number = {voice.voice_number: voice for voice in measure.voices}
    sources: list[_VoiceSource] = []
    for assigned_voice in staff.voices:
        is_unison = staff.is_split and len(sung_voices) == 1
        read_voice = (
            sung_voices[0]
            if is_unison
            else voices_by_read_number.get(assigned_voice.read_voice_number)
        )
        if read_voice is not None:
            sources.append(_VoiceSource(read_voice=read_voice, assigned_voice=assigned_voice))
    return sources


def _part_voices(*, staff: _PartStaff, measure: PageMeasure, part_id: ElementId) -> list[Voice]:
    """Take the part's voices of one staff's measure, under the part's voice and staff numbers."""
    return [
        Voice(
            voice_number=source.assigned_voice.voice_number_in_part,
            staff_number=source.assigned_voice.staff_number_in_part,
            events=tuple(
                _event_on_voice_line(
                    event=event, part_id=part_id, assigned_voice=source.assigned_voice
                )
                for event in source.read_voice.events
            ),
        )
        for source in _voice_sources(staff=staff, measure=measure)
    ]


def _part_spanner_ends(*, staff: _PartStaff, measure: PageMeasure) -> list[SpannerEnd]:
    """The slur and hairpin ends of the part's voices, under the part's voice numbers."""
    return [
        replace(spanner_end, voice_number=source.assigned_voice.voice_number_in_part)
        for source in _voice_sources(staff=staff, measure=measure)
        for spanner_end in measure.spanner_ends
        if spanner_end.voice_number == source.read_voice.voice_number
    ]


def _direction_on_staff(*, direction: Direction, staff_number: int) -> Direction:
    """Move a direction of a read staff to the staff's number in the part."""
    place = replace(direction.place, staff_number=staff_number)
    return replace(direction, place=place)


def _event_on_voice_line(
    *, event: Event, part_id: ElementId, assigned_voice: AssignedVoice
) -> Event:
    """Give an event, or each note of a chord, the ids of the voice line it is written on."""
    voice_number = assigned_voice.voice_number_in_part
    match event:
        case Note() | Rest():
            event_id = event_id_on_voice_line(
                event_id=event.element_id, part_id=part_id, voice_number=voice_number
            )
            return replace(event, element_id=event_id)
        case Chord():
            notes = tuple(
                replace(
                    note,
                    element_id=event_id_on_voice_line(
                        event_id=note.element_id, part_id=part_id, voice_number=voice_number
                    ),
                )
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

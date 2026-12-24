"""The part assignment of a sheet as it is stored with its job: Pydantic models and conversions.

A page retry adds to the first reading's assignment, so it is kept. The JSON carries its own
`format_version`, which follows the same rules as the stored score's (see
`app.storage.formats.stored_score`).
"""

from typing import Final, Literal

from app.domain.parts.model.part_assignment import (
    AssignedVoice,
    PartAssignment,
    StaffAssignment,
    StaffPosition,
    SurveyNotice,
)
from app.domain.parts.model.part_identity import PartIdentity
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.instrument import Instrument
from app.domain.score.instruments.voice_type import VoiceLineType, VoiceType
from app.storage.formats.stored_elements import StoredModel
from app.storage.formats.stored_score import StoredTransposition, StoredVoiceLineType
from app.storage.formats.stored_score_conversion import stored_transposition_from_transposition
from app.storage.formats.stored_score_loading import transposition_from_stored_transposition

CURRENT_PART_ASSIGNMENT_FORMAT_VERSION: Final = 1


class StoredPartIdentity(StoredModel):
    """A stored `PartIdentity`."""

    element_id: str
    name: str
    instrument: Instrument | None
    transposition: StoredTransposition | None = None
    voice_type: VoiceType | None = None
    voice_line_types: tuple[StoredVoiceLineType, ...]
    shares_staff_with: str | None


class StoredStaffPosition(StoredModel):
    """A stored `StaffPosition`."""

    page_number: int
    system_number: int
    staff_number: int


class StoredAssignedVoice(StoredModel):
    """A stored `AssignedVoice`."""

    part_id: str
    staff_number_in_part: int
    read_voice_number: int
    voice_number_in_part: int


class StoredStaffAssignment(StoredModel):
    """A stored `StaffAssignment`."""

    position: StoredStaffPosition
    voices: tuple[StoredAssignedVoice, ...]


class StoredPartAssignment(StoredModel):
    """A `PartAssignment` without the v2 staff count mismatches, which are not used any more."""

    format_version: Literal[1]
    parts: tuple[StoredPartIdentity, ...]
    staff_assignments: tuple[StoredStaffAssignment, ...]
    skipped_positions: tuple[StoredStaffPosition, ...]
    guessed_positions: tuple[StoredStaffPosition, ...]
    survey_notice: SurveyNotice | None = None


def stored_json_from_part_assignment(part_assignment: PartAssignment) -> str:
    """Write the assignment as the JSON that is stored."""
    stored = StoredPartAssignment(
        format_version=CURRENT_PART_ASSIGNMENT_FORMAT_VERSION,
        parts=tuple(_stored_part(part) for part in part_assignment.parts),
        staff_assignments=tuple(
            StoredStaffAssignment(
                position=_stored_position(assignment.position),
                voices=tuple(_stored_voice(voice) for voice in assignment.voices),
            )
            for assignment in part_assignment.staff_assignments
        ),
        skipped_positions=_stored_positions(part_assignment.skipped_positions),
        guessed_positions=_stored_positions(part_assignment.guessed_positions),
        survey_notice=part_assignment.survey_notice,
    )
    return stored.model_dump_json()


def part_assignment_from_stored_json(stored_json: str) -> PartAssignment:
    """Read a stored assignment, validated because data from the database is boundary data."""
    stored = StoredPartAssignment.model_validate_json(stored_json)
    return PartAssignment(
        parts=tuple(_part(part) for part in stored.parts),
        staff_assignments=tuple(
            StaffAssignment(
                position=_position(assignment.position),
                voices=tuple(_voice(voice) for voice in assignment.voices),
            )
            for assignment in stored.staff_assignments
        ),
        skipped_positions=frozenset(_position(p) for p in stored.skipped_positions),
        guessed_positions=frozenset(_position(p) for p in stored.guessed_positions),
        survey_notice=stored.survey_notice,
    )


def _stored_part(part: PartIdentity) -> StoredPartIdentity:
    return StoredPartIdentity(
        element_id=part.element_id,
        name=part.name,
        instrument=part.instrument,
        transposition=stored_transposition_from_transposition(part.transposition),
        voice_type=part.voice_type,
        voice_line_types=tuple(
            StoredVoiceLineType(
                voice_number=line_type.voice_number,
                voice_type=line_type.voice_type,
            )
            for line_type in part.voice_line_types
        ),
        shares_staff_with=part.shares_staff_with,
    )


def _part(stored: StoredPartIdentity) -> PartIdentity:
    shares_staff_with = stored.shares_staff_with
    return PartIdentity(
        element_id=element_id_from_text(stored.element_id),
        name=stored.name,
        instrument=stored.instrument,
        transposition=transposition_from_stored_transposition(stored.transposition),
        voice_type=stored.voice_type,
        voice_line_types=tuple(
            VoiceLineType(voice_number=line.voice_number, voice_type=line.voice_type)
            for line in stored.voice_line_types
        ),
        shares_staff_with=None
        if shares_staff_with is None
        else element_id_from_text(shares_staff_with),
    )


def _stored_positions(positions: frozenset[StaffPosition]) -> tuple[StoredStaffPosition, ...]:
    ordered = sorted(positions, key=lambda p: (p.page_number, p.system_number, p.staff_number))
    return tuple(_stored_position(position) for position in ordered)


def _stored_position(position: StaffPosition) -> StoredStaffPosition:
    return StoredStaffPosition(
        page_number=position.page_number,
        system_number=position.system_number,
        staff_number=position.staff_number,
    )


def _position(stored: StoredStaffPosition) -> StaffPosition:
    return StaffPosition(
        page_number=stored.page_number,
        system_number=stored.system_number,
        staff_number=stored.staff_number,
    )


def _stored_voice(voice: AssignedVoice) -> StoredAssignedVoice:
    return StoredAssignedVoice(
        part_id=voice.part_id,
        staff_number_in_part=voice.staff_number_in_part,
        read_voice_number=voice.read_voice_number,
        voice_number_in_part=voice.voice_number_in_part,
    )


def _voice(stored: StoredAssignedVoice) -> AssignedVoice:
    return AssignedVoice(
        part_id=element_id_from_text(stored.part_id),
        staff_number_in_part=stored.staff_number_in_part,
        read_voice_number=stored.read_voice_number,
        voice_number_in_part=stored.voice_number_in_part,
    )

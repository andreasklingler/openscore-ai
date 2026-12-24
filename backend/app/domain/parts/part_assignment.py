"""Part assignment: which part or parts each staff of the sheet belongs to.

The sheet survey, the user's choice or the staves read decide it (see `voice_assignment`,
`app.domain.parts.sheet_description`). See part assignment in
docs/spec/modules/layout.md. Pure domain code without I/O.
"""

from dataclasses import dataclass
from enum import StrEnum

from app.domain.parts.part_identity import (
    PartIdentity,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.provenance import (
    FIRST_PAGE_NUMBER,
    FIRST_SYSTEM_NUMBER,
)
from app.domain.score.basics.signatures import (
    FIRST_STAFF_NUMBER,
)
from app.domain.score.model.measure import (
    FIRST_VOICE_NUMBER,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
    require_not_empty,
    require_unique,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffPosition:
    """Where a staff stands on the sheet.

    Attributes:
        page_number: The page in the uploaded PDF, counted from 1.
        system_number: The system on the page, counted from 1 from the top.
        staff_number: The staff in its system, counted from 1 from the top.
    """

    page_number: int
    system_number: int
    staff_number: int

    def __post_init__(self) -> None:
        """Check that all numbers are counted from 1."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )
        require_at_least(
            field_name="system_number", value=self.system_number, minimum=FIRST_SYSTEM_NUMBER
        )
        require_at_least(
            field_name="staff_number", value=self.staff_number, minimum=FIRST_STAFF_NUMBER
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AssignedVoice:
    """A part written on a staff.

    Attributes:
        part_id: The part, e.g. `P2`.
        staff_number_in_part: Which of the part's own staves this is, counted from 1. Not the
            staff's place in its system.
        read_voice_number: The voice as read on the staff: 1 for the only voice or the one
            with stems up, 2 for stems down.
        voice_number_in_part: The part's voice line that voice belongs to, counted from 1.
    """

    part_id: ElementId
    staff_number_in_part: int = FIRST_STAFF_NUMBER
    read_voice_number: int = FIRST_VOICE_NUMBER
    voice_number_in_part: int = FIRST_VOICE_NUMBER

    def __post_init__(self) -> None:
        """Check that the staff and voice numbers are counted from 1."""
        require_at_least(
            field_name="staff_number_in_part",
            value=self.staff_number_in_part,
            minimum=FIRST_STAFF_NUMBER,
        )
        require_at_least(
            field_name="read_voice_number",
            value=self.read_voice_number,
            minimum=FIRST_VOICE_NUMBER,
        )
        require_at_least(
            field_name="voice_number_in_part",
            value=self.voice_number_in_part,
            minimum=FIRST_VOICE_NUMBER,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffAssignment:
    """Which part or parts one staff holds.

    Attributes:
        position: The staff on the sheet.
        voices: The voices written on the staff. v2 has one; v3 has one per voice number read
            on the staff, which can name the same part twice.
    """

    position: StaffPosition
    voices: tuple[AssignedVoice, ...]

    def __post_init__(self) -> None:
        """Check that the staff holds at least one part."""
        require_not_empty(field_name="voices", values=self.voices)


class SurveyNotice(StrEnum):
    """Why the sheet survey does not name the parts, to be told to the user."""

    NO_SURVEY = "no_survey"
    STAFF_COUNT_DIFFERS = "staff_count_differs"
    CHOICE_STAFF_COUNT_DIFFERS = "choice_staff_count_differs"


@dataclass(frozen=True, slots=True, kw_only=True)
class PartAssignment:
    """The parts of a sheet and which staff belongs to which part.

    Attributes:
        parts: The parts from top to bottom, as many as the largest system has staves; empty
            when no page holds a system.
        staff_assignments: One per staff, in reading order: by page, system and staff.
        skipped_positions: Staves of parts the user skipped; they have no assignment (v3).
        guessed_positions: Staves whose part is only a guess (v3).
        survey_notice: Why the parts are not named by the sheet survey; None when they are, or
            no survey was asked for.
    """

    parts: tuple[PartIdentity, ...]
    staff_assignments: tuple[StaffAssignment, ...]
    skipped_positions: frozenset[StaffPosition] = frozenset()
    guessed_positions: frozenset[StaffPosition] = frozenset()
    survey_notice: SurveyNotice | None = None

    def __post_init__(self) -> None:
        """Check that parts and staves are listed once and staves name only known parts."""
        part_ids = [part.element_id for part in self.parts]
        require_unique(field_name="part ids", values=part_ids)
        positions = [assignment.position for assignment in self.staff_assignments]
        require_unique(field_name="staff positions", values=positions)
        assigned_part_ids = {
            voice.part_id for assignment in self.staff_assignments for voice in assignment.voices
        }
        unknown_part_ids = assigned_part_ids.difference(part_ids)
        if unknown_part_ids:
            message = f"staves are assigned to unknown parts: {sorted(unknown_part_ids)}"
            raise InvalidDomainValueError(message)

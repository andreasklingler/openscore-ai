"""Apply the user's confirmed reading choice to the parts and the metadata of a sheet.

The choice wins over the survey and over the labels read per page. Its staves are those of the
first system; they are used only when the sheet's first system has as many. See "Reading
choice" in docs/spec/modules/survey.md. Pure domain code without I/O.
"""

from collections.abc import Sequence
from dataclasses import replace

from app.domain.assembly import PartIdentity
from app.domain.first_system import (
    PERFORMERS_ON_A_SHARED_STAFF,
    first_system_positions,
    performers_by_part,
)
from app.domain.layout import PageLayout
from app.domain.part_assignment import PartAssignment, SurveyNotice
from app.domain.reading_choice import PerformerChoice, ReadingChoice, ReadingStaffChoice
from app.domain.score.score import Score
from app.domain.score.voice_type import VoiceLineType
from app.domain.staff_layout_choice import StaffChoice, StaffLayoutChoice, StaffSharing


def layout_choice_from_reading_choice(*, choice: ReadingChoice) -> StaffLayoutChoice:
    """Which staves to skip, split into two parts or keep as one part."""
    return StaffLayoutChoice(
        staves=tuple(
            StaffChoice(
                staff_number=staff.staff_number,
                sharing=_sharing_of(staff),
                is_skipped=staff.is_skipped,
            )
            for staff in choice.staves
        )
    )


def _sharing_of(staff: ReadingStaffChoice) -> StaffSharing:
    """One performer is one part; two are split unless the user joined them."""
    if len(staff.performers) < PERFORMERS_ON_A_SHARED_STAFF:
        return StaffSharing.JOINT
    return staff.sharing or StaffSharing.SPLIT


def reading_choice_fits_assignment(
    *, choice: ReadingChoice, part_assignment: PartAssignment
) -> bool:
    """Whether the choice names as many staves as the first system of the sheet has."""
    return len(choice.staves) == len(first_system_positions(part_assignment))


def choice_to_send(*, choice: ReadingChoice | None) -> ReadingChoice | None:
    """Return the choice only if the reading needs it, which is when it skips a staff.

    The part names are applied to the score without the AI, and sending them alone did not
    make the reading better in a test on a real page.
    """
    if choice is None or not any(staff.is_skipped for staff in choice.staves):
        return None
    return choice


def choice_for_page(
    *, choice: ReadingChoice | None, page_layout: PageLayout | None
) -> ReadingChoice | None:
    """Return the choice to send with one page, or None to read all of the page.

    A staff can only be told apart by its place in its system, so a choice is sent only when
    every system found on the page shows as many staves as the choice lists.
    """
    if choice is None or page_layout is None or len(page_layout.systems) == 0:
        return None
    if any(len(system.staves) != len(choice.staves) for system in page_layout.systems):
        return None
    return choice


def choice_for_reading(
    *, choice: ReadingChoice | None, part_assignment: PartAssignment
) -> ReadingChoice | None:
    """Return the choice the pages of a sheet with this assignment are to be read with.

    A choice that did not fit the sheet is not used: the staves it skips are parts of the score
    then, so their notes must be read.
    """
    if part_assignment.survey_notice is SurveyNotice.CHOICE_STAFF_COUNT_DIFFERS:
        return None
    return choice_to_send(choice=choice)


def part_assignment_with_reading_choice(
    *, part_assignment: PartAssignment, choice: ReadingChoice
) -> PartAssignment:
    """Name the parts, and give them voices and instruments, as the user confirmed them.

    When the choice does not fit the sheet, the parts stay as they are and the assignment says
    so.
    """
    if not reading_choice_fits_assignment(choice=choice, part_assignment=part_assignment):
        return replace(part_assignment, survey_notice=SurveyNotice.CHOICE_STAFF_COUNT_DIFFERS)
    chosen_performers = performers_by_part(
        part_assignment=part_assignment,
        performers_by_staff_number={
            staff.staff_number: staff.performers for staff in choice.staves
        },
    )
    parts = tuple(
        _part_as_chosen(part=part, performers=chosen_performers.get(part.element_id, ()))
        for part in part_assignment.parts
    )
    return replace(part_assignment, parts=parts)


def score_with_reading_choice_metadata(*, score: Score, choice: ReadingChoice) -> Score:
    """Take title, composer and date exactly as the user confirmed them, empty ones included."""
    metadata = choice.metadata
    return replace(
        score,
        title=metadata.title,
        composer=metadata.composer,
        date_text=metadata.date_text,
    )


def _part_as_chosen(*, part: PartIdentity, performers: Sequence[PerformerChoice]) -> PartIdentity:
    """Name the part after its performers; one performer also gives voice or instrument."""
    if not performers:
        return part
    name = "/".join(performer.name for performer in performers)
    if len(performers) > 1:
        return replace(
            part, name=name, instrument=None, voice_line_types=_voice_line_types(performers)
        )
    (performer,) = performers
    return replace(
        part,
        name=name,
        voice_type=performer.voice_type,
        instrument=performer.instrument,
        voice_line_types=(),
    )


def _voice_line_types(performers: Sequence[PerformerChoice]) -> tuple[VoiceLineType, ...]:
    """Who sings which voice line of a joint part; empty unless both are choir voices."""
    voice_types = [performer.voice_type for performer in performers if performer.voice_type]
    if len(voice_types) != len(performers):
        return ()
    return tuple(
        VoiceLineType(voice_number=voice_number, voice_type=voice_type)
        for voice_number, voice_type in enumerate(voice_types, start=1)
    )

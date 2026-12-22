"""Apply what the sheet survey found to the parts and the metadata of a sheet.

The survey describes the staves of the first system of the page it looked at. It is used for the
parts only when it names as many staves as the sheet's first system has; its title, composer and
date are used either way. See "Applied to the score" in docs/spec/modules/survey.md. Pure domain
code without I/O.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import replace

from app.domain.assembly import PartIdentity
from app.domain.part_assignment import (
    PartAssignment,
    StaffAssignment,
    StaffPosition,
    SurveyNotice,
)
from app.domain.score.element_id import ElementId
from app.domain.score.instrument import Instrument
from app.domain.score.score import Score
from app.domain.sheet_survey import SheetSurvey, SurveyPerformer, SurveyStaff
from app.domain.staff_layout_choice import StaffChoice, StaffLayoutChoice, StaffSharing

PERFORMERS_ON_A_SHARED_STAFF = 2
# One player plays everything on their staff, also where the survey lists the instrument twice.
SINGLE_PLAYER_INSTRUMENTS = frozenset(
    {Instrument.PIANO, Instrument.HARPSICHORD, Instrument.ORGAN, Instrument.HARP, Instrument.GUITAR}
)


def layout_choice_from_survey(*, survey: SheetSurvey) -> StaffLayoutChoice:
    """Split every staff the survey names two performers for into two parts.

    A piano or another single player's instrument listed twice does not split its staff: a
    chosen split would also keep the staff out of its keyboard part. Staff numbers the sheet's
    first system lacks are ignored by part assignment.
    """
    return StaffLayoutChoice(
        staves=tuple(
            StaffChoice(staff_number=staff.staff_number, sharing=StaffSharing.SPLIT)
            for staff in survey.staves
            if _is_shared_by_two(staff)
        )
    )


def _is_shared_by_two(staff: SurveyStaff) -> bool:
    """Whether two performers who make two parts share the staff."""
    if len(staff.performers) != PERFORMERS_ON_A_SHARED_STAFF:
        return False
    return not _is_one_player(staff.performers)


def _is_one_player(performers: Sequence[SurveyPerformer]) -> bool:
    """Whether all the performers are the same single player's instrument."""
    instruments = {performer.instrument for performer in performers}
    return len(instruments) == 1 and instruments <= SINGLE_PLAYER_INSTRUMENTS


def survey_fits_assignment(*, survey: SheetSurvey, part_assignment: PartAssignment) -> bool:
    """Whether the survey names as many staves as the first system of the sheet has."""
    return len(survey.staves) == len(_first_system_positions(part_assignment))


def part_assignment_with_survey(
    *, part_assignment: PartAssignment, survey: SheetSurvey
) -> PartAssignment:
    """Name the parts, and give them voices and instruments, as the survey found them.

    A part takes them from the staff of the first system it is read from. A part the survey says
    nothing about, or that is not on the first system, stays as it is. When the survey does not
    fit the sheet, the parts stay as they are and the assignment says so.
    """
    if not survey_fits_assignment(survey=survey, part_assignment=part_assignment):
        return replace(part_assignment, survey_notice=SurveyNotice.STAFF_COUNT_DIFFERS)
    performers_by_part = _performers_by_part(part_assignment=part_assignment, survey=survey)
    parts = tuple(
        _part_as_surveyed(part=part, performers=performers_by_part.get(part.element_id, ()))
        for part in part_assignment.parts
    )
    return replace(part_assignment, parts=_numbered_where_names_repeat(parts))


def score_with_survey_metadata(*, score: Score, survey: SheetSurvey) -> Score:
    """Take title, composer and date from the survey where it read them."""
    metadata = survey.metadata
    return replace(
        score,
        title=metadata.title or score.title,
        composer=metadata.composer or score.composer,
        date_text=metadata.date_text or score.date_text,
    )


def _first_system_positions(part_assignment: PartAssignment) -> list[StaffPosition]:
    """The staves of the first system, read or skipped, from the top."""
    positions = [assignment.position for assignment in part_assignment.staff_assignments]
    positions.extend(part_assignment.skipped_positions)
    if not positions:
        return []
    first_system = min((p.page_number, p.system_number) for p in positions)
    return sorted(
        (p for p in positions if (p.page_number, p.system_number) == first_system),
        key=lambda p: p.staff_number,
    )


def _performers_by_part(
    *, part_assignment: PartAssignment, survey: SheetSurvey
) -> dict[ElementId, tuple[SurveyPerformer, ...]]:
    """Who the survey found for each part on the first system.

    A part read from one voice of a shared staff takes that voice's performer. A part that holds
    a whole staff takes all its performers.
    """
    first_system = set(_first_system_positions(part_assignment))
    staves_by_number = {staff.staff_number: staff for staff in survey.staves}
    performers_by_part: dict[ElementId, tuple[SurveyPerformer, ...]] = {}
    for assignment in part_assignment.staff_assignments:
        if assignment.position not in first_system:
            continue
        staff = staves_by_number[assignment.position.staff_number]
        for part_id in {voice.part_id for voice in assignment.voices}:
            performers_by_part.setdefault(
                part_id,
                _performers_of_part(part_id=part_id, assignment=assignment, staff=staff),
            )
    return performers_by_part


def _performers_of_part(
    *, part_id: ElementId, assignment: StaffAssignment, staff: SurveyStaff
) -> tuple[SurveyPerformer, ...]:
    """The performers of one part on one staff.

    None for a split staff the survey names only one performer for: that would give both
    parts the same name and voice.
    """
    is_shared_with_another_part = len({voice.part_id for voice in assignment.voices}) > 1
    if not is_shared_with_another_part:
        return staff.performers
    if len(staff.performers) < PERFORMERS_ON_A_SHARED_STAFF:
        return ()
    read_voice_number = next(
        voice.read_voice_number for voice in assignment.voices if voice.part_id == part_id
    )
    return (staff.performers[read_voice_number - 1],)


def _part_as_surveyed(*, part: PartIdentity, performers: Sequence[SurveyPerformer]) -> PartIdentity:
    """Name the part after its performers; one performer also gives voice or instrument."""
    if performers and _is_one_player(performers):
        performers = performers[:1]
    names = [name for performer in performers if (name := _performer_name(performer))]
    if not names or len(names) != len(performers):
        return part
    if len(performers) > 1:
        return replace(part, name="/".join(names), instrument=None)
    (performer,) = performers
    return replace(
        part, name=names[0], voice_type=performer.voice_type, instrument=performer.instrument
    )


def _performer_name(performer: SurveyPerformer) -> str | None:
    """`Soprano` or `Piano`; None when the survey does not say who it is."""
    if performer.voice_type is not None:
        return performer.voice_type.value.capitalize()
    if performer.instrument is not None and performer.instrument is not Instrument.OTHER:
        return performer.instrument.value.replace("_", " ").capitalize()
    return None


def _numbered_where_names_repeat(parts: Sequence[PartIdentity]) -> tuple[PartIdentity, ...]:
    """Tell parts of one name apart: `Soprano 1`, `Soprano 2`, skipping names already taken."""
    name_counts = Counter(part.name for part in parts)
    taken_names = {part.name for part in parts}
    numbered_parts: list[PartIdentity] = []
    for part in parts:
        if name_counts[part.name] == 1:
            numbered_parts.append(part)
            continue
        number = 1
        while f"{part.name} {number}" in taken_names:
            number += 1
        numbered_name = f"{part.name} {number}"
        taken_names.add(numbered_name)
        numbered_parts.append(replace(part, name=numbered_name))
    return tuple(numbered_parts)

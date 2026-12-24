"""The confirmed reading choice: its rules, how it names parts and how it is stored."""

import pytest

from app.domain.parts.assignment.sheet_description import (
    description_from_reading_choice,
    part_assignment_with_description,
)
from app.domain.parts.model.part_assignment import PartAssignment, SurveyNotice
from app.domain.score.instruments.voice_type import VoiceType
from app.domain.shared.validation import InvalidDomainValueError
from app.domain.sheet.pages import PageMetadata
from app.domain.sheet.reading_choice import PerformerChoice, ReadingChoice, ReadingStaffChoice
from app.domain.sheet.sheet_survey import LyricsLanguage
from app.domain.sheet.staff_layout_choice import StaffLayoutChoice, StaffSharing
from app.storage.formats.stored_reading_choice import (
    reading_choice_from_stored_json,
    stored_json_from_reading_choice,
)
from tests.unit.domain.parts.test_survey_application import assignment_of, names

SOPRANO = PerformerChoice(name="Sopran", voice_type=VoiceType.SOPRANO)
ALTO = PerformerChoice(name="Alt", voice_type=VoiceType.ALTO)


def layout_choice_from_reading_choice(*, choice: ReadingChoice) -> StaffLayoutChoice:
    return description_from_reading_choice(choice=choice).layout_choice


def part_assignment_with_reading_choice(
    *, part_assignment: PartAssignment, choice: ReadingChoice
) -> PartAssignment:
    return part_assignment_with_description(
        part_assignment=part_assignment,
        description=description_from_reading_choice(choice=choice),
    )


def choice_of(*staves: ReadingStaffChoice) -> ReadingChoice:
    return ReadingChoice(staves=staves, metadata=PageMetadata())


def test_two_performers_are_split_unless_joined_and_skips_are_kept() -> None:
    choice = choice_of(
        ReadingStaffChoice(staff_number=1, performers=(SOPRANO, ALTO)),
        ReadingStaffChoice(staff_number=2, performers=(SOPRANO, ALTO), sharing=StaffSharing.JOINT),
        ReadingStaffChoice(staff_number=3, performers=(ALTO,), is_skipped=True),
    )

    layout_choice = layout_choice_from_reading_choice(choice=choice)

    assert [(staff.sharing, staff.is_skipped) for staff in layout_choice.staves] == [
        (StaffSharing.SPLIT, False),
        (StaffSharing.JOINT, False),
        (StaffSharing.JOINT, True),
    ]


def test_split_parts_take_the_confirmed_names_and_voices() -> None:
    choice = choice_of(ReadingStaffChoice(staff_number=1, performers=(SOPRANO, ALTO)))

    named = part_assignment_with_reading_choice(
        part_assignment=assignment_of((1, 2)), choice=choice
    )

    assert names(named) == ["Sopran", "Alt"]
    assert [part.voice_type for part in named.parts] == [VoiceType.SOPRANO, VoiceType.ALTO]


def test_a_stored_choice_reads_back_the_same() -> None:
    choice = ReadingChoice(
        staves=(
            ReadingStaffChoice(
                staff_number=1, performers=(SOPRANO, ALTO), sharing=StaffSharing.JOINT
            ),
        ),
        metadata=PageMetadata(title="Abendlied"),
        lyrics_language=LyricsLanguage.GERMAN,
    )

    stored_json = stored_json_from_reading_choice(choice)

    assert reading_choice_from_stored_json(stored_json) == choice


def test_a_choice_cannot_skip_every_staff() -> None:
    with pytest.raises(InvalidDomainValueError):
        choice_of(ReadingStaffChoice(staff_number=1, performers=(ALTO,), is_skipped=True))


def test_a_choice_for_another_staff_count_keeps_the_parts_and_says_so() -> None:
    choice = choice_of(ReadingStaffChoice(staff_number=1, performers=(ALTO,)))

    named = part_assignment_with_reading_choice(
        part_assignment=assignment_of((1,), (2,)), choice=choice
    )

    assert names(named) == ["Part 1", "Part 2"]
    assert named.survey_notice is SurveyNotice.CHOICE_STAFF_COUNT_DIFFERS

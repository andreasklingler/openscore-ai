"""The confirmed reading choice: its rules, how it names parts and how it is stored."""

from dataclasses import replace

import pytest

from app.domain.parts.part_assignment import (
    PartAssignment,
    SurveyNotice,
)
from app.domain.parts.reading_choice_application import (
    choice_for_reading,
)
from app.domain.parts.sheet_description import (
    description_from_reading_choice,
    part_assignment_with_description,
    score_with_description_metadata,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.instruments.voice_type import (
    VoiceLineType,
    VoiceType,
)
from app.domain.score.model.score import (
    Score,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.domain.sheet.pages import (
    PageMetadata,
)
from app.domain.sheet.reading_choice import (
    PerformerChoice,
    ReadingChoice,
    ReadingStaffChoice,
)
from app.domain.sheet.sheet_survey import (
    LyricsLanguage,
)
from app.domain.sheet.staff_layout_choice import (
    StaffLayoutChoice,
    StaffSharing,
)
from app.storage.formats.stored_reading_choice import (
    reading_choice_from_stored_json,
    stored_json_from_reading_choice,
)
from tests.support.sample_scores import smallest_score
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


def score_with_reading_choice_metadata(*, score: Score, choice: ReadingChoice) -> Score:
    return score_with_description_metadata(
        score=score, description=description_from_reading_choice(choice=choice)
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


def test_a_joint_part_names_both_and_keeps_who_sings_which_voice() -> None:
    choice = choice_of(ReadingStaffChoice(staff_number=1, performers=(SOPRANO, ALTO)))

    named = part_assignment_with_reading_choice(part_assignment=assignment_of((1,)), choice=choice)

    assert names(named) == ["Sopran/Alt"]
    assert named.parts[0].voice_line_types == (
        VoiceLineType(voice_number=1, voice_type=VoiceType.SOPRANO),
        VoiceLineType(voice_number=2, voice_type=VoiceType.ALTO),
    )


def test_a_performer_cannot_be_both_voice_and_instrument() -> None:
    with pytest.raises(InvalidDomainValueError):
        PerformerChoice(name="x", voice_type=VoiceType.ALTO, instrument=Instrument.PIANO)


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


def test_a_choice_must_list_the_staves_from_the_top() -> None:
    with pytest.raises(InvalidDomainValueError):
        choice_of(ReadingStaffChoice(staff_number=2, performers=(ALTO,)))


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


def test_an_emptied_title_stays_empty() -> None:
    choice = choice_of(ReadingStaffChoice(staff_number=1, performers=(ALTO,)))
    score = replace(smallest_score(), title="Read title")

    confirmed = score_with_reading_choice_metadata(score=score, choice=choice)

    assert confirmed.title is None


def test_a_skipping_choice_that_did_not_fit_is_not_read_with() -> None:
    performers = (PerformerChoice(name="Soprano"),)
    choice = ReadingChoice(
        staves=(
            ReadingStaffChoice(staff_number=1, performers=performers),
            ReadingStaffChoice(staff_number=2, performers=performers, is_skipped=True),
        ),
        metadata=PageMetadata(),
    )
    fitting = PartAssignment(parts=(), staff_assignments=())
    unfitting = replace(fitting, survey_notice=SurveyNotice.CHOICE_STAFF_COUNT_DIFFERS)

    assert choice_for_reading(choice=choice, part_assignment=fitting) is choice
    assert choice_for_reading(choice=choice, part_assignment=unfitting) is None
    assert choice_for_reading(choice=None, part_assignment=fitting) is None
    names_only = ReadingChoice(staves=choice.staves[:1], metadata=PageMetadata())
    assert choice_for_reading(choice=names_only, part_assignment=fitting) is None

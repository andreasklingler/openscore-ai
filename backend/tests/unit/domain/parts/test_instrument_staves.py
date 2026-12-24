"""One instrument on several staves: what the survey pre-fills and what the user confirms."""

from dataclasses import replace

import pytest

from app.domain.parts.part_assignment import (
    StaffPosition,
)
from app.domain.parts.sheet_description import (
    description_from_reading_choice,
    description_from_survey,
    staff_numbers_joined_to_staff_above,
)
from app.domain.parts.staff_mapping import (
    staff_mapping_from_readings,
)
from app.domain.parts.staff_readings import (
    StaffReading,
)
from app.domain.parts.voice_assignment import (
    part_assignment_from_mapping,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.domain.sheet.layout import (
    BraceGroup,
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
    PerformerKind,
    SheetSurvey,
    SurveyFeatures,
    SurveyPerformer,
    SurveyStaff,
)
from app.storage.formats.stored_reading_choice import (
    reading_choice_from_stored_json,
    stored_json_from_reading_choice,
)

ORGAN = SurveyPerformer(performer_kind=PerformerKind.INSTRUMENT, instrument=Instrument.ORGAN)
FLUTE = SurveyPerformer(performer_kind=PerformerKind.INSTRUMENT, instrument=Instrument.FLUTE)


def _survey(*staves: tuple[SurveyPerformer, int | None]) -> SheetSurvey:
    features = SurveyFeatures(
        has_lyrics=False,
        has_dynamics=False,
        has_two_voices_on_a_staff=False,
        has_chords=False,
        lyrics_language=None,
    )
    survey_staves = tuple(
        SurveyStaff(staff_number=number, performers=(performer,), brace_group=brace, confidence=0.9)
        for number, (performer, brace) in enumerate(staves, start=1)
    )
    return SheetSurvey(metadata=PageMetadata(), staves=survey_staves, features=features)


@pytest.mark.parametrize(
    ("instrument", "label", "joined_staff_numbers"),
    [
        (Instrument.FLUTE, None, frozenset[int]()),
        (Instrument.VIOLIN, None, frozenset[int]()),
        (None, "Klavier", frozenset({2})),
    ],
    ids=["two flutes", "two violins", "named by the label only"],
)
def test_only_instruments_read_on_several_staves_are_pre_joined(
    instrument: Instrument | None, label: str | None, joined_staff_numbers: frozenset[int]
) -> None:
    performer = SurveyPerformer(
        performer_kind=PerformerKind.INSTRUMENT if instrument else PerformerKind.UNKNOWN,
        instrument=instrument,
    )
    survey = _survey((performer, 1), (performer, 1))
    labelled = replace(survey.staves[0], printed_label=label)
    survey = replace(survey, staves=(labelled, survey.staves[1]))

    assert staff_numbers_joined_to_staff_above(survey=survey) == joined_staff_numbers


def test_a_staff_with_a_second_performer_is_not_pre_joined() -> None:
    unknown = SurveyPerformer(performer_kind=PerformerKind.UNKNOWN)
    survey = _survey((ORGAN, 1), (ORGAN, 1))
    shared = replace(survey.staves[0], performers=(ORGAN, unknown))
    survey = replace(survey, staves=(shared, survey.staves[1]))

    assert staff_numbers_joined_to_staff_above(survey=survey) == frozenset()


@pytest.mark.parametrize(
    "instrument", [Instrument.HARMONIUM, Instrument.CELESTA, Instrument.ACCORDION]
)
def test_braced_staves_of_a_keyboard_instrument_listed_twice_are_pre_joined(
    instrument: Instrument,
) -> None:
    performer = SurveyPerformer(performer_kind=PerformerKind.INSTRUMENT, instrument=instrument)
    survey = _survey((performer, 1), (performer, 1))
    doubled = replace(survey.staves[0], performers=(performer, performer))
    survey = replace(survey, staves=(doubled, survey.staves[1]))

    assert staff_numbers_joined_to_staff_above(survey=survey) == frozenset({2})


def _staff_choice(*, staff_number: int, is_joined: bool | None) -> ReadingStaffChoice:
    organ = PerformerChoice(name="Organ", instrument=Instrument.ORGAN)
    return ReadingStaffChoice(
        staff_number=staff_number, performers=(organ,), is_joined_to_staff_above=is_joined
    )


def _choice(joined: tuple[bool | None, ...]) -> ReadingChoice:
    staves = tuple(
        _staff_choice(staff_number=number, is_joined=is_joined)
        for number, is_joined in enumerate(joined, start=1)
    )
    return ReadingChoice(staves=staves, metadata=PageMetadata())


def _braced_readings_labelled_organ() -> list[StaffReading]:
    brace = BraceGroup(first_staff_number=1, last_staff_number=2)
    return [
        StaffReading(
            position=StaffPosition(page_number=1, system_number=1, staff_number=number),
            part_label="Orgel" if number == 1 else None,
            measure_count=4,
            measures_with_notes_count=4,
            two_voice_measure_count=0,
            brace_group=brace,
        )
        for number in (1, 2)
    ]


def test_braced_staves_of_one_instrument_are_joined() -> None:
    survey = _survey((FLUTE, None), (ORGAN, 1), (ORGAN, 1), (ORGAN, 1))

    assert staff_numbers_joined_to_staff_above(survey=survey) == {3, 4}
    choices = description_from_survey(survey=survey).layout_choice.staves
    assert [(choice.staff_number, choice.keyboard_group) for choice in choices] == [
        (2, 1),
        (3, 1),
        (4, 1),
    ]


def test_a_brace_over_two_instruments_does_not_join_them() -> None:
    survey = _survey((FLUTE, 1), (ORGAN, 1))

    assert staff_numbers_joined_to_staff_above(survey=survey) == frozenset()


def test_confirmed_joined_staves_become_one_part() -> None:
    description = description_from_reading_choice(choice=_choice((False, False, True)))
    mapping = staff_mapping_from_readings(
        [
            StaffReading(
                position=StaffPosition(page_number=1, system_number=1, staff_number=number),
                part_label=None,
                measure_count=4,
                measures_with_notes_count=4,
                two_voice_measure_count=0,
                brace_group=None,
            )
            for number in (1, 2, 3)
        ]
    )

    assignment = part_assignment_from_mapping(mapping=mapping, choice=description.layout_choice)

    assert len(assignment.parts) == 2
    staff_numbers_in_part = [
        next(voice.staff_number_in_part for voice in staff.voices)
        for staff in assignment.staff_assignments
    ]
    assert staff_numbers_in_part == [1, 1, 2]


@pytest.mark.parametrize(
    ("joined", "part_count"),
    [((None, None), 1), ((False, False), 2), ((False, True), 1)],
    ids=["not asked", "kept apart", "joined"],
)
def test_staves_the_user_kept_apart_are_not_joined_by_their_brace(
    joined: tuple[bool | None, ...], part_count: int
) -> None:
    description = description_from_reading_choice(choice=_choice(joined))
    mapping = staff_mapping_from_readings(_braced_readings_labelled_organ())

    assignment = part_assignment_from_mapping(mapping=mapping, choice=description.layout_choice)

    assert len(assignment.parts) == part_count


def test_the_top_staff_cannot_be_joined() -> None:
    with pytest.raises(InvalidDomainValueError, match="no staff above"):
        _choice((True,))


def test_a_staff_with_two_parts_cannot_be_joined() -> None:
    two = (PerformerChoice(name="Soprano"), PerformerChoice(name="Alto"))
    shared = ReadingStaffChoice(staff_number=1, performers=two)

    with pytest.raises(InvalidDomainValueError, match="cannot be joined"):
        ReadingChoice(
            staves=(shared, _staff_choice(staff_number=2, is_joined=True)),
            metadata=PageMetadata(),
        )


def test_joined_staves_are_stored() -> None:
    choice = _choice((False, True))

    assert reading_choice_from_stored_json(stored_json_from_reading_choice(choice)) == choice

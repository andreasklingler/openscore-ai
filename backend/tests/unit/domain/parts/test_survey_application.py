"""What the sheet survey says about the parts and the metadata, applied to a sheet."""

from dataclasses import replace

import pytest

from app.domain.parts.assignment.sheet_description import (
    description_from_reading_choice,
    description_from_survey,
    part_assignment_with_description,
)
from app.domain.parts.model.part_assignment import (
    AssignedVoice,
    PartAssignment,
    StaffAssignment,
    StaffPosition,
    SurveyNotice,
)
from app.domain.parts.model.part_identity import PartIdentity
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.instrument import Instrument
from app.domain.score.instruments.instrument_transposition import InstrumentKey
from app.domain.score.instruments.transposition import Transposition
from app.domain.score.instruments.voice_type import VoiceType
from app.domain.sheet.pages import PageMetadata
from app.domain.sheet.reading_choice import PerformerChoice, ReadingChoice, ReadingStaffChoice
from app.domain.sheet.sheet_survey import (
    PerformerKind,
    SheetSurvey,
    SurveyFeatures,
    SurveyPerformer,
    SurveyStaff,
)
from app.domain.sheet.staff_layout_choice import StaffLayoutChoice, StaffSharing
from app.storage.formats.stored_part_assignment import (
    part_assignment_from_stored_json,
    stored_json_from_part_assignment,
)


def voice(voice_type: VoiceType) -> SurveyPerformer:
    return SurveyPerformer(performer_kind=PerformerKind.VOICE, voice_type=voice_type)


PIANO = SurveyPerformer(performer_kind=PerformerKind.INSTRUMENT, instrument=Instrument.PIANO)
HORN = SurveyPerformer(performer_kind=PerformerKind.INSTRUMENT, instrument=Instrument.HORN)
SOPRANO = voice(VoiceType.SOPRANO)
ALTO = voice(VoiceType.ALTO)
TENOR = voice(VoiceType.TENOR)
BASS = voice(VoiceType.BASS)


def layout_choice_from_survey(*, survey: SheetSurvey) -> StaffLayoutChoice:
    return description_from_survey(survey=survey).layout_choice


def part_assignment_with_survey(
    *, part_assignment: PartAssignment, survey: SheetSurvey
) -> PartAssignment:
    return part_assignment_with_description(
        part_assignment=part_assignment, description=description_from_survey(survey=survey)
    )


def survey_of(*performers_per_staff: tuple[SurveyPerformer, ...]) -> SheetSurvey:
    staves = tuple(
        SurveyStaff(staff_number=number, performers=performers, confidence=0.5)
        for number, performers in enumerate(performers_per_staff, start=1)
    )
    features = SurveyFeatures(
        has_lyrics=False,
        has_dynamics=False,
        has_two_voices_on_a_staff=False,
        has_chords=False,
        lyrics_language=None,
    )
    return SheetSurvey(metadata=PageMetadata(), staves=staves, features=features)


def assignment_of(*part_numbers_per_staff: tuple[int, ...]) -> PartAssignment:
    """Parts named `Part k`; a staff with two numbers is split between those parts."""
    part_count = max(number for numbers in part_numbers_per_staff for number in numbers)
    parts = tuple(
        PartIdentity(element_id=ElementId(f"P{number}"), name=f"Part {number}")
        for number in range(1, part_count + 1)
    )
    staff_assignments = tuple(
        StaffAssignment(
            position=StaffPosition(page_number=1, system_number=1, staff_number=staff_number),
            voices=tuple(
                AssignedVoice(
                    part_id=ElementId(f"P{part_number}"),
                    staff_number_in_part=1,
                    read_voice_number=read_voice,
                    voice_number_in_part=1,
                )
                for read_voice, part_number in enumerate(numbers, start=1)
            ),
        )
        for staff_number, numbers in enumerate(part_numbers_per_staff, start=1)
    )
    return PartAssignment(parts=parts, staff_assignments=staff_assignments)


def names(part_assignment: PartAssignment) -> list[str]:
    return [part.name for part in part_assignment.parts]


def test_split_choir_staves_are_named_after_their_voices() -> None:
    survey = survey_of((SOPRANO, ALTO), (TENOR, BASS))

    named = part_assignment_with_survey(
        part_assignment=assignment_of((1, 2), (3, 4)), survey=survey
    )

    assert names(named) == ["Soprano", "Alto", "Tenor", "Bass"]
    assert [part.voice_type for part in named.parts] == [
        VoiceType.SOPRANO,
        VoiceType.ALTO,
        VoiceType.TENOR,
        VoiceType.BASS,
    ]
    assert named.survey_notice is None


def test_parts_of_one_name_are_numbered_and_instruments_are_set() -> None:
    survey = survey_of((SOPRANO,), (SOPRANO,), (PIANO,))

    named = part_assignment_with_survey(
        part_assignment=assignment_of((1,), (2,), (3,)), survey=survey
    )

    assert names(named) == ["Soprano 1", "Soprano 2", "Piano"]
    assert named.parts[2].instrument is Instrument.PIANO


def test_another_staff_count_keeps_the_parts_and_says_so() -> None:
    survey = survey_of((SOPRANO,))

    named = part_assignment_with_survey(part_assignment=assignment_of((1,), (2,)), survey=survey)

    assert names(named) == ["Part 1", "Part 2"]
    assert named.survey_notice is SurveyNotice.STAFF_COUNT_DIFFERS


def test_only_staves_with_two_performers_are_split() -> None:
    choice = layout_choice_from_survey(survey=survey_of((SOPRANO, ALTO), (PIANO,)))

    assert [(c.staff_number, c.sharing) for c in choice.staves] == [(1, StaffSharing.SPLIT)]


def test_two_horns_on_a_staff_stay_one_part() -> None:
    choice = layout_choice_from_survey(survey=survey_of((HORN, HORN)))

    assert [(c.staff_number, c.sharing) for c in choice.staves] == [(1, StaffSharing.JOINT)]


B_FLAT_DOWN = Transposition(diatonic_steps=-1, semitones=-2)
HORN_IN_F = Transposition(diatonic_steps=-4, semitones=-7)


def transposing_assignment(transposition: Transposition | None) -> PartAssignment:
    assignment = assignment_of((1,))
    (part,) = assignment.parts
    horn = replace(part, instrument=Instrument.HORN, transposition=transposition)
    return replace(assignment, parts=(horn,))


@pytest.mark.parametrize(
    ("key", "transposition"), [(InstrumentKey.B_FLAT, B_FLAT_DOWN), (None, None)]
)
def test_the_confirmed_key_replaces_the_one_read(
    key: InstrumentKey | None, transposition: Transposition | None
) -> None:
    performer = PerformerChoice(name="Horn", instrument=Instrument.HORN, instrument_key=key)
    choice = ReadingChoice(
        staves=(ReadingStaffChoice(staff_number=1, performers=(performer,)),),
        metadata=PageMetadata(),
    )

    named = part_assignment_with_description(
        part_assignment=transposing_assignment(HORN_IN_F),
        description=description_from_reading_choice(choice=choice),
    )

    assert named.parts[0].transposition == transposition


def test_the_transposition_is_stored_with_the_assignment() -> None:
    assignment = transposing_assignment(HORN_IN_F)

    stored_json = stored_json_from_part_assignment(assignment)

    assert part_assignment_from_stored_json(stored_json) == assignment

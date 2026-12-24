"""What the sheet survey says about the parts and the metadata, applied to a sheet."""

from dataclasses import replace

import pytest

from app.domain.parts.part_assignment import (
    AssignedVoice,
    PartAssignment,
    StaffAssignment,
    StaffPosition,
    SurveyNotice,
)
from app.domain.parts.part_identity import (
    PartIdentity,
)
from app.domain.parts.sheet_description import (
    description_from_reading_choice,
    description_from_survey,
    part_assignment_with_description,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.instruments.instrument_transposition import (
    InstrumentKey,
)
from app.domain.score.instruments.transposition import (
    Transposition,
)
from app.domain.score.instruments.voice_type import (
    VoiceType,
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
from app.domain.sheet.staff_layout_choice import (
    StaffLayoutChoice,
    StaffSharing,
)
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


def test_an_unknown_performer_leaves_the_part_as_it_is() -> None:
    survey = survey_of((SurveyPerformer(performer_kind=PerformerKind.UNKNOWN),))

    named = part_assignment_with_survey(part_assignment=assignment_of((1,)), survey=survey)

    assert names(named) == ["Part 1"]


def test_another_staff_count_keeps_the_parts_and_says_so() -> None:
    survey = survey_of((SOPRANO,))

    named = part_assignment_with_survey(part_assignment=assignment_of((1,), (2,)), survey=survey)

    assert names(named) == ["Part 1", "Part 2"]
    assert named.survey_notice is SurveyNotice.STAFF_COUNT_DIFFERS


def test_only_staves_with_two_performers_are_split() -> None:
    choice = layout_choice_from_survey(survey=survey_of((SOPRANO, ALTO), (PIANO,)))

    assert [(c.staff_number, c.sharing) for c in choice.staves] == [(1, StaffSharing.SPLIT)]


def test_voice_type_and_notice_are_stored() -> None:
    survey = survey_of((SOPRANO,))
    named = part_assignment_with_survey(part_assignment=assignment_of((1,)), survey=survey)
    assignment = replace(named, survey_notice=SurveyNotice.NO_SURVEY)

    stored_json = stored_json_from_part_assignment(assignment)

    assert part_assignment_from_stored_json(stored_json) == assignment


def test_a_split_staff_with_one_surveyed_performer_keeps_its_parts() -> None:
    survey = survey_of((SOPRANO,))

    named = part_assignment_with_survey(part_assignment=assignment_of((1, 2)), survey=survey)

    assert names(named) == ["Part 1", "Part 2"]
    assert [part.voice_type for part in named.parts] == [None, None]


def test_two_performers_on_one_instrument_do_not_split_the_staff() -> None:
    choice = layout_choice_from_survey(survey=survey_of((PIANO, PIANO)))

    assert choice.staves == ()


def test_numbering_skips_a_name_that_is_already_taken() -> None:
    assignment = assignment_of((1,), (2,))
    third_part = PartIdentity(element_id=ElementId("P3"), name="Soprano 1")
    assignment = replace(assignment, parts=(*assignment.parts, third_part))

    named = part_assignment_with_survey(
        part_assignment=assignment, survey=survey_of((SOPRANO,), (SOPRANO,))
    )

    assert names(named) == ["Soprano 2", "Soprano 3", "Soprano 1"]


def test_a_piano_listed_twice_on_a_staff_is_one_piano() -> None:
    survey = survey_of((PIANO, PIANO))

    named = part_assignment_with_survey(part_assignment=assignment_of((1,)), survey=survey)

    assert names(named) == ["Piano"]
    assert named.parts[0].instrument is Instrument.PIANO


def test_two_horns_on_a_staff_stay_one_part() -> None:
    choice = layout_choice_from_survey(survey=survey_of((HORN, HORN)))

    assert [(c.staff_number, c.sharing) for c in choice.staves] == [(1, StaffSharing.JOINT)]


def test_a_horn_pair_the_survey_names_is_one_part_with_one_name() -> None:
    named = part_assignment_with_survey(
        part_assignment=assignment_of((1,)), survey=survey_of((HORN, HORN))
    )

    assert names(named) == ["Horn"]
    assert named.parts[0].instrument is Instrument.HORN


def test_a_survey_becomes_an_unconfirmed_description_with_unnamed_performers_as_none() -> None:
    unknown = SurveyPerformer(performer_kind=PerformerKind.UNKNOWN)

    description = description_from_survey(survey=survey_of((SOPRANO, unknown)))

    assert description.is_confirmed is False
    (soprano, unnamed) = description.performers_by_staff_number[1]
    assert soprano is not None
    assert soprano.name == "Soprano"
    assert unnamed is None


B_FLAT_DOWN = Transposition(diatonic_steps=-1, semitones=-2)
HORN_IN_F = Transposition(diatonic_steps=-4, semitones=-7)


def labelled_survey(*, performer: SurveyPerformer, printed_label: str) -> SheetSurvey:
    survey = survey_of((performer,))
    (staff,) = survey.staves
    return replace(survey, staves=(replace(staff, printed_label=printed_label),))


def transposing_assignment(transposition: Transposition | None) -> PartAssignment:
    assignment = assignment_of((1,))
    (part,) = assignment.parts
    horn = replace(part, instrument=Instrument.HORN, transposition=transposition)
    return replace(assignment, parts=(horn,))


def test_a_guess_takes_the_key_from_the_staff_label() -> None:
    survey = labelled_survey(performer=HORN, printed_label="Horn in F")

    named = part_assignment_with_survey(part_assignment=assignment_of((1,)), survey=survey)

    assert named.parts[0].transposition == HORN_IN_F


def test_a_guess_without_a_key_keeps_the_one_the_reading_found() -> None:
    named = part_assignment_with_survey(
        part_assignment=transposing_assignment(HORN_IN_F), survey=survey_of((HORN,))
    )

    assert named.parts[0].transposition == HORN_IN_F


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


@pytest.mark.parametrize(
    ("second_key", "instrument", "transposition"),
    [(InstrumentKey.F, Instrument.HORN, HORN_IN_F), (InstrumentKey.E_FLAT, None, None)],
)
def test_two_players_in_one_part_keep_a_shared_instrument_and_key(
    second_key: InstrumentKey, instrument: Instrument | None, transposition: Transposition | None
) -> None:
    performers = tuple(
        PerformerChoice(name="Horn", instrument=Instrument.HORN, instrument_key=key)
        for key in (InstrumentKey.F, second_key)
    )
    staff = ReadingStaffChoice(staff_number=1, performers=performers, sharing=StaffSharing.JOINT)
    choice = ReadingChoice(staves=(staff,), metadata=PageMetadata())

    named = part_assignment_with_description(
        part_assignment=transposing_assignment(HORN_IN_F),
        description=description_from_reading_choice(choice=choice),
    )

    assert named.parts[0].instrument is instrument
    assert named.parts[0].transposition == transposition


def test_two_unlisted_instruments_on_a_staff_are_not_taken_for_one() -> None:
    other = SurveyPerformer(performer_kind=PerformerKind.INSTRUMENT, instrument=Instrument.OTHER)

    choice = layout_choice_from_survey(survey=survey_of((other, other)))

    assert [staff.sharing for staff in choice.staves] == [StaffSharing.SPLIT]

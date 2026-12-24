from app.domain.score.basics.instrument import Instrument
from app.domain.score.basics.signatures import Clef
from app.domain.score.instruments.voice_type import VoiceType
from app.domain.sheet.pages import PageMetadata
from app.domain.sheet.sheet_survey import (
    PerformerKind,
    SurveyPerformer,
    SurveyStaff,
)
from app.llm.survey.survey_conversion import sheet_survey_from_output
from tests.unit.llm.survey.sample_outputs import (
    sample_organ_pedal_staff,
    sample_organ_staff,
    sample_survey_output,
    sample_survey_staff,
    sample_voice_performer,
    validated_survey,
)


def test_shared_choir_staff_keeps_both_voices_with_the_upper_one_first() -> None:
    soprano = sample_voice_performer(voice_type="soprano")
    alto = sample_voice_performer(voice_type="alto")
    staff = sample_survey_staff(staff_number=1, performers=[soprano, alto])
    staff["printed_label"] = " S. A. "
    output = validated_survey(sample_survey_output(staves=[staff]))

    survey = sheet_survey_from_output(output=output)

    expected_staff = SurveyStaff(
        staff_number=1,
        printed_label="S. A.",
        performers=(
            SurveyPerformer(performer_kind=PerformerKind.VOICE, voice_type=VoiceType.SOPRANO),
            SurveyPerformer(performer_kind=PerformerKind.VOICE, voice_type=VoiceType.ALTO),
        ),
        clef=Clef.TREBLE,
        confidence=0.9,
    )
    assert survey.staves == (expected_staff,)


def test_instrument_is_converted() -> None:
    staff = sample_organ_staff(staff_number=1, brace_group=1)
    output = validated_survey(sample_survey_output(staves=[staff]))

    survey = sheet_survey_from_output(output=output)

    expected_performer = SurveyPerformer(
        performer_kind=PerformerKind.INSTRUMENT, instrument=Instrument.ORGAN
    )
    assert survey.staves[0].performers == (expected_performer,)


def test_pedal_staff_below_the_brace_joins_the_organ() -> None:
    staves = [
        sample_organ_staff(staff_number=1, brace_group=1),
        sample_organ_staff(staff_number=2, brace_group=1),
        sample_organ_pedal_staff(staff_number=3),
    ]
    output = validated_survey(sample_survey_output(staves=staves))

    survey = sheet_survey_from_output(output=output)

    assert [staff.brace_group for staff in survey.staves] == [1, 1, 1]


def test_metadata_is_taken_and_blank_text_counts_as_not_printed() -> None:
    survey_output = sample_survey_output(staves=[])
    survey_output["title"] = "Kyrie"
    survey_output["composer"] = "  "
    survey_output["date_text"] = "Ostern 1891"
    output = validated_survey(survey_output)

    survey = sheet_survey_from_output(output=output)

    assert survey.metadata == PageMetadata(title="Kyrie", composer=None, date_text="Ostern 1891")

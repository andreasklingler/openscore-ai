import pytest

from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.basics.signatures import (
    Clef,
)
from app.domain.score.instruments.voice_type import (
    VoiceType,
)
from app.domain.sheet.pages import (
    PageMetadata,
)
from app.domain.sheet.sheet_survey import (
    LyricsLanguage,
    PerformerKind,
    SurveyFeatures,
    SurveyPerformer,
    SurveyStaff,
)
from app.llm.survey.output_schema import (
    SheetSurveyOutput,
)
from app.llm.survey.survey_conversion import (
    sheet_survey_from_output,
)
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


def test_unknown_performer_is_converted() -> None:
    staff = sample_survey_staff(staff_number=1, performers=[{"performer_kind": "unknown"}])
    output = validated_survey(sample_survey_output(staves=[staff]))

    survey = sheet_survey_from_output(output=output)

    assert survey.staves[0].performers == (SurveyPerformer(performer_kind=PerformerKind.UNKNOWN),)


def test_pedal_staff_below_the_brace_joins_the_organ() -> None:
    staves = [
        sample_organ_staff(staff_number=1, brace_group=1),
        sample_organ_staff(staff_number=2, brace_group=1),
        sample_organ_pedal_staff(staff_number=3),
    ]
    output = validated_survey(sample_survey_output(staves=staves))

    survey = sheet_survey_from_output(output=output)

    assert [staff.brace_group for staff in survey.staves] == [1, 1, 1]


def test_pedal_staff_inside_the_brace_keeps_its_group() -> None:
    pedal_staff = sample_organ_pedal_staff(staff_number=3)
    pedal_staff["brace_group"] = 1
    staves = [
        sample_organ_staff(staff_number=1, brace_group=1),
        sample_organ_staff(staff_number=2, brace_group=1),
        pedal_staff,
    ]
    output = validated_survey(sample_survey_output(staves=staves))

    survey = sheet_survey_from_output(output=output)

    assert [staff.brace_group for staff in survey.staves] == [1, 1, 1]
    assert survey.staves[2].is_pedal


def test_other_voice_and_unclear_clef_are_none() -> None:
    staff = sample_survey_staff(
        staff_number=1, performers=[sample_voice_performer(voice_type=None)]
    )
    staff["clef"] = None
    output = validated_survey(sample_survey_output(staves=[staff]))

    survey = sheet_survey_from_output(output=output)

    assert survey.staves[0].performers == (SurveyPerformer(performer_kind=PerformerKind.VOICE),)
    assert survey.staves[0].clef is None


def test_other_staff_below_the_brace_stays_outside_the_group() -> None:
    staves = [
        sample_organ_staff(staff_number=1, brace_group=1),
        sample_organ_staff(staff_number=2, brace_group=None),
    ]
    output = validated_survey(sample_survey_output(staves=staves))

    survey = sheet_survey_from_output(output=output)

    assert survey.staves[1].brace_group is None


def test_staves_listed_in_any_order_come_out_from_top_to_bottom() -> None:
    staves = [
        sample_organ_staff(staff_number=2, brace_group=1),
        sample_organ_staff(staff_number=1, brace_group=1),
    ]
    output = validated_survey(sample_survey_output(staves=staves))

    survey = sheet_survey_from_output(output=output)

    assert [staff.staff_number for staff in survey.staves] == [1, 2]


def test_metadata_is_taken_and_blank_text_counts_as_not_printed() -> None:
    survey_output = sample_survey_output(staves=[])
    survey_output["title"] = "Kyrie"
    survey_output["composer"] = "  "
    survey_output["date_text"] = "Ostern 1891"
    output = validated_survey(survey_output)

    survey = sheet_survey_from_output(output=output)

    assert survey.metadata == PageMetadata(title="Kyrie", composer=None, date_text="Ostern 1891")


def test_features_are_converted() -> None:
    output = validated_survey(sample_survey_output(staves=[]))

    survey = sheet_survey_from_output(output=output)

    assert survey.features == SurveyFeatures(
        has_lyrics=True,
        has_dynamics=False,
        has_two_voices_on_a_staff=True,
        has_chords=False,
        lyrics_language=None,
    )


@pytest.mark.parametrize(
    ("has_lyrics", "expected_language"), [(True, LyricsLanguage.LATIN), (False, None)]
)
def test_lyrics_language_is_kept_only_for_a_page_with_lyrics(
    *, has_lyrics: bool, expected_language: LyricsLanguage | None
) -> None:
    raw_output = sample_survey_output(staves=[])
    raw_output["features"] = {
        "has_lyrics": has_lyrics,
        "has_dynamics": False,
        "has_two_voices_on_a_staff": False,
        "has_chords": False,
        "lyrics_language": "latin",
    }

    survey = sheet_survey_from_output(output=SheetSurveyOutput.model_validate(raw_output))

    assert survey.features.lyrics_language == expected_language

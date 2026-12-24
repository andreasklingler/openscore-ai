import pytest
from pydantic import JsonValue, ValidationError

from app.llm.survey.output_schema import sheet_survey_json_schema
from tests.unit.llm.survey.sample_outputs import (
    sample_instrument_performer,
    sample_survey_output,
    sample_survey_staff,
    sample_voice_performer,
    validated_survey,
)
from tests.unit.llm.transcription.strict_mode import strict_mode_problems


def test_staff_shared_by_two_voices_is_accepted() -> None:
    soprano = sample_voice_performer(voice_type="soprano")
    alto = sample_voice_performer(voice_type="alto")
    staff = sample_survey_staff(staff_number=1, performers=[soprano, alto])

    output = validated_survey(sample_survey_output(staves=[staff]))

    assert len(output.staves[0].performers) == 2


@pytest.mark.parametrize(
    "performer",
    [
        pytest.param(
            {"performer_kind": "voice", "voice_type": "alto", "instrument": "flute"},
            id="voice with an instrument",
        ),
        pytest.param(
            {"performer_kind": "instrument", "instrument": None}, id="instrument without its name"
        ),
        pytest.param(
            {"performer_kind": "unknown", "voice_type": "alto"}, id="unknown with a voice type"
        ),
        pytest.param(
            {"performer_kind": "instrument", "instrument": "kazoo"}, id="instrument not in the list"
        ),
    ],
)
def test_performer_whose_fields_do_not_fit_its_kind_is_rejected(performer: JsonValue) -> None:
    staff = sample_survey_staff(staff_number=1, performers=[performer])

    with pytest.raises(ValidationError, match="performers"):
        validated_survey(sample_survey_output(staves=[staff]))


@pytest.mark.parametrize("second_staff_number", [1, 3])
def test_repeated_or_skipped_staff_number_is_rejected(second_staff_number: int) -> None:
    flute = sample_instrument_performer(instrument="flute")
    staves = [
        sample_survey_staff(staff_number=1, performers=[flute]),
        sample_survey_staff(staff_number=second_staff_number, performers=[flute]),
    ]

    with pytest.raises(ValidationError, match="staff numbers"):
        validated_survey(sample_survey_output(staves=staves))


def test_json_schema_meets_openai_strict_mode_rules() -> None:
    schema = sheet_survey_json_schema()

    assert strict_mode_problems(schema=dict(schema)) == []

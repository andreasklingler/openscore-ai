import pytest
from pydantic import ValidationError

from app.llm.transcription.schemas.voiced_output_schema import (
    VoicedPageOutput,
    voiced_page_json_schema,
)
from tests.unit.llm.transcription.sample_outputs import (
    sample_measure_output,
    sample_multi_staff_page_output,
    sample_note_output,
    sample_staff_output,
    validated,
)
from tests.unit.llm.transcription.strict_mode import strict_mode_problems


def test_two_systems_of_two_staves_are_accepted() -> None:
    measure = sample_measure_output(events=[sample_note_output()])
    staves = [
        sample_staff_output(system_number=1, staff_number=1, measures=[measure]),
        sample_staff_output(system_number=1, staff_number=2, measures=[measure]),
        sample_staff_output(system_number=2, staff_number=1, measures=[measure]),
        sample_staff_output(system_number=2, staff_number=2, measures=[measure]),
    ]

    output = validated(sample_multi_staff_page_output(staves=staves))

    assert len(output.staves) == 4


def test_staves_in_any_order_are_accepted() -> None:
    staves = [
        sample_staff_output(system_number=2, staff_number=1, measures=[]),
        sample_staff_output(system_number=1, staff_number=2, measures=[]),
        sample_staff_output(system_number=1, staff_number=1, measures=[]),
    ]

    output = validated(sample_multi_staff_page_output(staves=staves))

    assert len(output.staves) == 3


def test_staff_listed_twice_is_rejected() -> None:
    staves = [
        sample_staff_output(system_number=1, staff_number=1, measures=[]),
        sample_staff_output(system_number=1, staff_number=1, measures=[]),
    ]

    with pytest.raises(ValidationError, match="staff numbers of system 1"):
        validated(sample_multi_staff_page_output(staves=staves))


def test_skipped_system_is_rejected() -> None:
    staves = [
        sample_staff_output(system_number=1, staff_number=1, measures=[]),
        sample_staff_output(system_number=3, staff_number=1, measures=[]),
    ]

    with pytest.raises(ValidationError, match="system numbers"):
        validated(sample_multi_staff_page_output(staves=staves))


def test_missing_metadata_field_is_rejected() -> None:
    page = sample_multi_staff_page_output(staves=[])
    del page["title"]

    with pytest.raises(ValidationError, match="title"):
        VoicedPageOutput.model_validate(page)


def test_json_schema_meets_openai_strict_mode_rules() -> None:
    schema = voiced_page_json_schema()

    assert strict_mode_problems(schema=dict(schema)) == []

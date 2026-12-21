import pytest
from pydantic import ValidationError

from app.llm.transcription.multi_staff_output_schema import (
    MultiStaffPageOutput,
    multi_staff_page_json_schema,
)
from tests.unit.llm.transcription.sample_outputs import (
    sample_measure_output,
    sample_multi_staff_page_output,
    sample_note_output,
    sample_staff_output,
    validated_multi_staff,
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

    output = validated_multi_staff(sample_multi_staff_page_output(staves=staves))

    assert len(output.staves) == 4


def test_page_without_staves_is_accepted() -> None:
    output = validated_multi_staff(sample_multi_staff_page_output(staves=[]))

    assert output.staves == ()


def test_staves_in_any_order_are_accepted() -> None:
    staves = [
        sample_staff_output(system_number=2, staff_number=1, measures=[]),
        sample_staff_output(system_number=1, staff_number=2, measures=[]),
        sample_staff_output(system_number=1, staff_number=1, measures=[]),
    ]

    output = validated_multi_staff(sample_multi_staff_page_output(staves=staves))

    assert len(output.staves) == 3


def test_metadata_and_part_label_are_read() -> None:
    staff = sample_staff_output(system_number=1, staff_number=1, measures=[])
    staff["part_label"] = "Sopran"
    page = sample_multi_staff_page_output(staves=[staff])
    page["title"] = "Kyrie"
    page["composer"] = "J. Haydn"
    page["date_text"] = "1782"

    output = validated_multi_staff(page)

    assert (output.title, output.composer, output.date_text) == ("Kyrie", "J. Haydn", "1782")
    assert output.staves[0].part_label == "Sopran"


def test_staff_listed_twice_is_rejected() -> None:
    staves = [
        sample_staff_output(system_number=1, staff_number=1, measures=[]),
        sample_staff_output(system_number=1, staff_number=1, measures=[]),
    ]

    with pytest.raises(ValidationError, match="staff numbers of system 1"):
        validated_multi_staff(sample_multi_staff_page_output(staves=staves))


def test_skipped_system_is_rejected() -> None:
    staves = [
        sample_staff_output(system_number=1, staff_number=1, measures=[]),
        sample_staff_output(system_number=3, staff_number=1, measures=[]),
    ]

    with pytest.raises(ValidationError, match="system numbers"):
        validated_multi_staff(sample_multi_staff_page_output(staves=staves))


def test_skipped_staff_in_a_system_is_rejected() -> None:
    staves = [
        sample_staff_output(system_number=1, staff_number=1, measures=[]),
        sample_staff_output(system_number=1, staff_number=3, measures=[]),
    ]

    with pytest.raises(ValidationError, match="staff numbers of system 1"):
        validated_multi_staff(sample_multi_staff_page_output(staves=staves))


@pytest.mark.parametrize("field_name", ["system_number", "staff_number"])
def test_numbers_below_one_are_rejected(field_name: str) -> None:
    staff = sample_staff_output(system_number=1, staff_number=1, measures=[])
    staff[field_name] = 0

    with pytest.raises(ValidationError, match=field_name):
        validated_multi_staff(sample_multi_staff_page_output(staves=[staff]))


def test_missing_metadata_field_is_rejected() -> None:
    page = sample_multi_staff_page_output(staves=[])
    del page["title"]

    with pytest.raises(ValidationError, match="title"):
        MultiStaffPageOutput.model_validate(page)


def test_json_schema_meets_openai_strict_mode_rules() -> None:
    schema = multi_staff_page_json_schema()

    assert strict_mode_problems(schema=dict(schema)) == []

import json
from typing import get_args

import pytest
from pydantic import JsonValue, ValidationError

from app.domain.score.duration import NoteValue
from app.domain.score.signatures import ALLOWED_BEAT_UNITS, Clef
from app.llm.transcription.output_schema import (
    BeatUnit,
    NoteOutput,
    PageTranscriptionOutput,
    RestOutput,
    page_transcription_json_schema,
)
from tests.unit.llm.transcription.sample_outputs import (
    JsonObject,
    sample_box,
    sample_measure_output,
    sample_note_output,
    sample_one_note_page,
    sample_page_output,
    sample_rest_output,
    validated,
)


def page_with_event(event: dict[str, JsonValue]) -> dict[str, JsonValue]:
    measure = sample_measure_output(events=[event])
    return sample_page_output(measures=[measure])


def page_with_measure_field(*, field_name: str, value: JsonValue) -> dict[str, JsonValue]:
    measure = sample_measure_output(events=[])
    measure[field_name] = value
    return sample_page_output(measures=[measure])


def strict_mode_problems(*, schema: JsonValue, path: str = "$") -> list[str]:
    """Walk a JSON schema and list what OpenAI's strict structured output would reject."""
    problems: list[str] = []
    if isinstance(schema, list):
        for index, item in enumerate(schema):
            problems += strict_mode_problems(schema=item, path=f"{path}[{index}]")
        return problems
    if not isinstance(schema, dict):
        return problems
    for unsupported_keyword in ("oneOf", "allOf", "discriminator", "default"):
        if unsupported_keyword in schema:
            problems.append(f"{path}: {unsupported_keyword}")
    pattern = schema.get("pattern")
    if isinstance(pattern, str) and "(?P<" in pattern:
        problems.append(f"{path}: pattern with a Python named group")
    properties = schema.get("properties")
    if isinstance(properties, dict):
        if schema.get("additionalProperties") is not False:
            problems.append(f"{path}: additionalProperties is not false")
        required = schema.get("required")
        if not isinstance(required, list) or set(required) != set(properties):
            problems.append(f"{path}: not every property is required")
    for key, value in schema.items():
        problems += strict_mode_problems(schema=value, path=f"{path}.{key}")
    return problems


def test_valid_page_output_is_accepted() -> None:
    output = validated(sample_one_note_page())

    event = output.measures[0].events[0]
    assert isinstance(event, NoteOutput)
    assert event.pitch == "F#4"
    assert event.note_value is NoteValue.QUARTER


def test_page_without_measures_is_accepted() -> None:
    output = validated(sample_page_output(measures=[]))

    assert output.measures == ()


def test_kind_rest_is_read_as_rest() -> None:
    output = validated(page_with_event(sample_rest_output()))

    assert isinstance(output.measures[0].events[0], RestOutput)


def test_rest_with_a_pitch_is_rejected() -> None:
    rest = sample_rest_output()
    rest["pitch"] = "C4"

    with pytest.raises(ValidationError):
        validated(page_with_event(rest))


def test_note_without_tied_to_next_is_rejected() -> None:
    note = sample_note_output()
    del note["tied_to_next"]

    with pytest.raises(ValidationError):
        validated(page_with_event(note))


@pytest.mark.parametrize("pitch", ["C##5", "Ebb4", "Bb3", "G0", "A9"])
def test_pitch_texts_with_accidentals_and_octaves_are_accepted(pitch: str) -> None:
    note = sample_note_output()
    note["pitch"] = pitch

    output = validated(page_with_event(note))

    assert isinstance(output.measures[0].events[0], NoteOutput)


@pytest.mark.parametrize("pitch", ["H4", "F#", "F#10", "f#4", "F###4", "F x4", " F4"])
def test_malformed_pitch_texts_are_rejected(pitch: str) -> None:
    note = sample_note_output()
    note["pitch"] = pitch

    with pytest.raises(ValidationError):
        validated(page_with_event(note))


def test_three_dots_are_rejected() -> None:
    note = sample_note_output()
    note["dots"] = 3

    with pytest.raises(ValidationError):
        validated(page_with_event(note))


@pytest.mark.parametrize("confidence", [-0.1, 1.1])
def test_confidence_outside_zero_to_one_is_rejected(confidence: float) -> None:
    note = sample_note_output()
    note["confidence"] = confidence

    with pytest.raises(ValidationError):
        validated(page_with_event(note))


def test_box_with_left_edge_right_of_right_edge_is_rejected() -> None:
    note = sample_note_output()
    note["box"] = {"x0": 0.5, "y0": 0.2, "x1": 0.4, "y1": 0.4}

    with pytest.raises(ValidationError, match="x0 must be left of x1"):
        validated(page_with_event(note))


def test_box_with_top_edge_below_bottom_edge_is_rejected() -> None:
    note = sample_note_output()
    note["box"] = {"x0": 0.1, "y0": 0.5, "x1": 0.4, "y1": 0.4}

    with pytest.raises(ValidationError, match="y0 must be above y1"):
        validated(page_with_event(note))


def test_box_outside_the_page_is_rejected() -> None:
    note = sample_note_output()
    note["box"] = {"x0": 0.1, "y0": 0.2, "x1": 1.2, "y1": 0.4}

    with pytest.raises(ValidationError):
        validated(page_with_event(note))


def test_note_alternative_of_a_rest_is_accepted() -> None:
    rest = sample_rest_output()
    rest["alternatives"] = [
        {
            "kind": "note",
            "pitch": "D5",
            "note_value": "half",
            "dots": 0,
            "tied_to_next": False,
            "confidence": 0.2,
        }
    ]

    output = validated(page_with_event(rest))

    assert len(output.measures[0].events[0].alternatives) == 1


def test_alternative_with_a_box_is_rejected() -> None:
    note = sample_note_output()
    note["alternatives"] = [
        {
            "kind": "rest",
            "note_value": "quarter",
            "dots": 0,
            "is_full_measure": False,
            "confidence": 0.2,
            "box": sample_box(),
        }
    ]

    with pytest.raises(ValidationError):
        validated(page_with_event(note))


def test_printed_signatures_and_clef_are_accepted() -> None:
    measure = sample_measure_output(events=[])
    measure["printed_number"] = "12a"
    measure["time_signature"] = {"beats": 6, "beat_unit": 8}
    measure["key_signature"] = {"fifths": -3}
    measure["clef"] = "bass"

    output = validated(sample_page_output(measures=[measure]))

    assert output.measures[0].printed_number == "12a"
    assert output.measures[0].clef is Clef.BASS


def test_beat_unit_that_names_no_note_value_is_rejected() -> None:
    page_output = page_with_measure_field(
        field_name="time_signature", value={"beats": 3, "beat_unit": 3}
    )

    with pytest.raises(ValidationError):
        validated(page_output)


def test_key_signature_beyond_seven_sharps_is_rejected() -> None:
    page_output = page_with_measure_field(field_name="key_signature", value={"fifths": 8})

    with pytest.raises(ValidationError):
        validated(page_output)


def test_unknown_clef_is_rejected() -> None:
    page_output = page_with_measure_field(field_name="clef", value="soprano")

    with pytest.raises(ValidationError):
        validated(page_output)


def multi_measure_rest_page(*, rest_count: int, events: list[JsonValue]) -> JsonObject:
    measure = sample_measure_output(events=events)
    measure["multi_measure_rest_count"] = rest_count
    return sample_page_output(measures=[measure])


def full_measure_rest_output() -> JsonObject:
    rest = sample_rest_output()
    rest["is_full_measure"] = True
    return rest


def test_multi_measure_rest_count_is_read() -> None:
    page_output = multi_measure_rest_page(rest_count=3, events=[full_measure_rest_output()])

    assert validated(page_output).measures[0].multi_measure_rest_count == 3


@pytest.mark.parametrize("rest_count", [0, 1, 100])
def test_multi_measure_rest_count_out_of_range_is_rejected(rest_count: int) -> None:
    page_output = multi_measure_rest_page(
        rest_count=rest_count, events=[full_measure_rest_output()]
    )

    with pytest.raises(ValidationError):
        validated(page_output)


@pytest.mark.parametrize(
    "events",
    [
        pytest.param([], id="no event"),
        pytest.param([sample_note_output()], id="a note"),
        pytest.param([sample_rest_output()], id="a rest not filling the measure"),
        pytest.param([full_measure_rest_output(), full_measure_rest_output()], id="two rests"),
    ],
)
def test_multi_measure_rest_without_exactly_one_full_measure_rest_is_rejected(
    events: list[JsonValue],
) -> None:
    page_output = multi_measure_rest_page(rest_count=2, events=events)

    with pytest.raises(ValidationError, match="multi-measure rest"):
        validated(page_output)


def test_output_is_read_from_json_text() -> None:
    json_text = json.dumps(sample_one_note_page())

    output = PageTranscriptionOutput.model_validate_json(json_text)

    assert len(output.measures) == 1


def test_beat_units_match_the_domain_beat_units() -> None:
    assert set(get_args(BeatUnit.__value__)) == ALLOWED_BEAT_UNITS


def test_json_schema_meets_openai_strict_mode_rules() -> None:
    schema = page_transcription_json_schema()

    assert strict_mode_problems(schema=dict(schema)) == []


def test_strict_mode_check_finds_python_named_groups_in_patterns() -> None:
    schema: JsonValue = {"type": "string", "pattern": "^(?P<step>[A-G])$"}

    assert strict_mode_problems(schema=schema) == ["$: pattern with a Python named group"]


def test_json_schema_root_is_an_object() -> None:
    schema = page_transcription_json_schema()

    assert schema["type"] == "object"

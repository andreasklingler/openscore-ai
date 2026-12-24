from typing import get_args

import pytest
from pydantic import JsonValue, ValidationError

from app.domain.score.basics.duration import NoteValue
from app.domain.score.basics.signatures import ALLOWED_BEAT_UNITS
from app.llm.transcription.schemas.output_schema import BeatUnit, NoteOutput, RestOutput
from app.llm.transcription.schemas.voiced_output_schema import (
    voiced_page_json_schema,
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


def test_valid_page_output_is_accepted() -> None:
    output = validated(sample_one_note_page())

    event = output.staves[0].measures[0].voices[0].events[0]
    assert isinstance(event, NoteOutput)
    assert event.pitch == "F#4"
    assert event.note_value is NoteValue.QUARTER


def test_rest_with_a_pitch_is_rejected() -> None:
    rest = sample_rest_output()
    rest["pitch"] = "C4"

    with pytest.raises(ValidationError):
        validated(page_with_event(rest))


@pytest.mark.parametrize("pitch", ["C##5", "Ebb4", "Bb3", "G0", "A9"])
def test_pitch_texts_with_accidentals_and_octaves_are_accepted(pitch: str) -> None:
    note = sample_note_output()
    note["pitch"] = pitch

    output = validated(page_with_event(note))

    assert isinstance(output.staves[0].measures[0].voices[0].events[0], NoteOutput)


@pytest.mark.parametrize("pitch", ["H4", "F#", "F#10", "f#4", "F###4", "F x4", " F4"])
def test_malformed_pitch_texts_are_rejected(pitch: str) -> None:
    note = sample_note_output()
    note["pitch"] = pitch

    with pytest.raises(ValidationError):
        validated(page_with_event(note))


def test_box_with_left_edge_right_of_right_edge_is_rejected() -> None:
    note = sample_note_output()
    note["box"] = {"x0": 0.5, "y0": 0.2, "x1": 0.4, "y1": 0.4}

    with pytest.raises(ValidationError, match="x0 must be left of x1"):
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

    event = output.staves[0].measures[0].voices[0].events[0]
    assert isinstance(event, RestOutput)
    assert len(event.alternatives) == 1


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


def test_beat_unit_that_names_no_note_value_is_rejected() -> None:
    page_output = page_with_measure_field(
        field_name="time_signature", value={"beats": 3, "beat_unit": 3}
    )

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


def test_beat_units_match_the_domain_beat_units() -> None:
    assert set(get_args(BeatUnit.__value__)) == ALLOWED_BEAT_UNITS


def test_json_schema_root_is_an_object() -> None:
    schema = voiced_page_json_schema()

    assert schema["type"] == "object"

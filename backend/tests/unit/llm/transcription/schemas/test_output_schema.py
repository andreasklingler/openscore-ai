from typing import get_args

import pytest
from pydantic import JsonValue, ValidationError

from app.domain.score.basics.duration import NoteValue
from app.domain.score.basics.signatures import ALLOWED_BEAT_UNITS
from app.llm.transcription.schemas.output_schema import BeatUnit, NoteOutput
from app.llm.transcription.schemas.voiced_output_schema import (
    voiced_page_json_schema,
)
from tests.unit.llm.transcription.sample_outputs import (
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


def test_beat_units_match_the_domain_beat_units() -> None:
    assert set(get_args(BeatUnit.__value__)) == ALLOWED_BEAT_UNITS


def test_json_schema_root_is_an_object() -> None:
    schema = voiced_page_json_schema()

    assert schema["type"] == "object"

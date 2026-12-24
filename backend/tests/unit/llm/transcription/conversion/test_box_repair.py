import json

import pytest
from pydantic import JsonValue

from app.llm.transcription.conversion.box_repair import (
    output_text_with_repaired_boxes,
)
from app.llm.transcription.notes.stage import (
    page_output_from_text,
)
from app.llm.transcription.schemas.output_schema import (
    NoteOutput,
)
from tests.unit.llm.transcription.sample_outputs import (
    sample_box,
    sample_measure_output,
    sample_note_output,
    sample_page_output,
)


def page_text_with_note_box(box: JsonValue) -> str:
    note = sample_note_output()
    note["box"] = box
    return json.dumps(sample_page_output(measures=[sample_measure_output(events=[note])]))


@pytest.mark.parametrize(
    ("box", "expected"),
    [
        ({"x0": 0.6, "y0": 0.2, "x1": 0.4, "y1": 0.3}, (0.4, 0.2, 0.6, 0.3)),
        ({"x0": 0.4, "y0": 0.3, "x1": 0.6, "y1": 0.2}, (0.4, 0.2, 0.6, 0.3)),
        ({"x0": -0.1, "y0": 0.2, "x1": 1.2, "y1": 0.3}, (0.0, 0.2, 1.0, 0.3)),
        ({"x0": 0.5, "y0": 0.2, "x1": 0.5, "y1": 0.3}, (0.5, 0.2, 0.501, 0.3)),
        ({"x0": 0.4, "y0": 1.0, "x1": 0.6, "y1": 1.0}, (0.4, 0.999, 0.6, 1.0)),
    ],
)
def test_a_page_with_an_impossible_box_is_read(
    box: dict[str, JsonValue], expected: tuple[float, float, float, float]
) -> None:
    output = page_output_from_text(page_text_with_note_box(box))

    event = output.staves[0].measures[0].voices[0].events[0]
    assert isinstance(event, NoteOutput)
    repaired = event.box
    assert (repaired.x0, repaired.y0, repaired.x1, repaired.y1) == pytest.approx(expected)


def test_an_answer_with_good_boxes_is_unchanged() -> None:
    text = page_text_with_note_box(sample_box())

    assert output_text_with_repaired_boxes(text) == text


@pytest.mark.parametrize(
    "text",
    ["not json", '{"box": null}', '{"box": {"x0": 0.1}}', '{"box": {"x0": "a"}}'],
)
def test_what_is_not_a_box_is_left_for_the_model_to_reject(text: str) -> None:
    assert output_text_with_repaired_boxes(text) == text


def test_a_page_with_an_impossible_measure_box_is_read() -> None:
    measure = sample_measure_output(events=[sample_note_output()])
    measure["box"] = {"x0": 0.6, "y0": 0.2, "x1": 0.4, "y1": 0.3}

    output = page_output_from_text(json.dumps(sample_page_output(measures=[measure])))

    repaired = output.staves[0].measures[0].box
    assert (repaired.x0, repaired.x1) == (0.4, 0.6)

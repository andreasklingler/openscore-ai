"""Small, valid AI outputs for tests, built as JSON-like data so tests can break one field."""

from collections.abc import Sequence

from pydantic import JsonValue

from app.llm.transcription.multi_staff_output_schema import MultiStaffPageOutput
from app.llm.transcription.output_schema import PageTranscriptionOutput

type JsonObject = dict[str, JsonValue]


def sample_box() -> JsonObject:
    return {"x0": 0.1, "y0": 0.2, "x1": 0.3, "y1": 0.4}


def sample_note_output() -> JsonObject:
    return {
        "kind": "note",
        "pitch": "F#4",
        "note_value": "quarter",
        "dots": 0,
        "tied_to_next": False,
        "box": sample_box(),
        "confidence": 0.9,
        "alternatives": [],
    }


def sample_rest_output() -> JsonObject:
    return {
        "kind": "rest",
        "note_value": "half",
        "dots": 1,
        "is_full_measure": False,
        "box": sample_box(),
        "confidence": 0.8,
        "alternatives": [],
    }


def sample_measure_output(*, events: Sequence[JsonValue]) -> JsonObject:
    return {
        "printed_number": None,
        "time_signature": None,
        "key_signature": None,
        "clef": None,
        "multi_measure_rest_count": None,
        "box": sample_box(),
        "confidence": 0.95,
        "events": list(events),
    }


def sample_page_output(*, measures: Sequence[JsonValue]) -> JsonObject:
    return {"measures": list(measures)}


def sample_one_note_page() -> JsonObject:
    measure = sample_measure_output(events=[sample_note_output()])
    return sample_page_output(measures=[measure])


def validated(page_output: JsonObject) -> PageTranscriptionOutput:
    return PageTranscriptionOutput.model_validate(page_output)


def sample_staff_output(
    *, system_number: int, staff_number: int, measures: Sequence[JsonValue]
) -> JsonObject:
    return {
        "system_number": system_number,
        "staff_number": staff_number,
        "part_label": None,
        "box": {"x0": 0.05, "y0": 0.1, "x1": 0.95, "y1": 0.2},
        "measures": list(measures),
    }


def sample_multi_staff_page_output(*, staves: Sequence[JsonValue]) -> JsonObject:
    return {"title": None, "composer": None, "date_text": None, "staves": list(staves)}


def validated_multi_staff(page_output: JsonObject) -> MultiStaffPageOutput:
    return MultiStaffPageOutput.model_validate(page_output)

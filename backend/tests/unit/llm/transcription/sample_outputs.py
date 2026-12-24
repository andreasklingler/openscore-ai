"""Small, valid AI outputs for tests, built as JSON-like data so tests can break one field."""

from collections.abc import Sequence

from pydantic import JsonValue

from app.domain.sheet.pages import (
    MultiStaffPage,
)
from app.llm.transcription.conversion.voiced_page_conversion import (
    multi_staff_page_from_voiced_output,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    VoicedPageOutput,
)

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
        "voices": [{"voice_number": 1, "stem_direction": None, "events": list(events)}],
    }


def sample_page_output(*, measures: Sequence[JsonValue]) -> JsonObject:
    """A page with one system of one staff, which holds the given measures."""
    staff = sample_staff_output(system_number=1, staff_number=1, measures=measures)
    return sample_multi_staff_page_output(staves=[staff])


def sample_one_note_page() -> JsonObject:
    measure = sample_measure_output(events=[sample_note_output()])
    return sample_page_output(measures=[measure])


def sample_staff_output(
    *, system_number: int, staff_number: int, measures: Sequence[JsonValue]
) -> JsonObject:
    return {
        "system_number": system_number,
        "staff_number": staff_number,
        "part_label": None,
        "measures": list(measures),
    }


def sample_multi_staff_page_output(*, staves: Sequence[JsonValue]) -> JsonObject:
    return {"title": None, "composer": None, "date_text": None, "staves": list(staves)}


def validated(page_output: JsonObject) -> VoicedPageOutput:
    return VoicedPageOutput.model_validate(page_output)


def page_from_output(*, output: VoicedPageOutput, page_number: int) -> MultiStaffPage:
    """Convert a validated page output; staff k of every system has ids of `Pk`."""
    return multi_staff_page_from_voiced_output(output=output, page_number=page_number)

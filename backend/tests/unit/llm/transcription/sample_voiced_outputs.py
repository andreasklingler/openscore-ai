"""Small, valid AI outputs with voices and chords (schema 4) for tests."""

import copy
from collections.abc import Sequence

from pydantic import JsonValue

from app.llm.transcription.marked_output_schema import MarkedPageOutput
from app.llm.transcription.voiced_output_schema import VoicedPageOutput
from tests.unit.llm.transcription.sample_outputs import (
    JsonObject,
    sample_box,
    sample_multi_staff_page_output,
    sample_note_output,
    sample_staff_output,
)


def sample_chord_note_output(*, pitch: str) -> JsonObject:
    return {
        "pitch": pitch,
        "tied_to_next": False,
        "box": sample_box(),
        "confidence": 0.7,
        "alternatives": [],
    }


def sample_chord_output(*, pitches: Sequence[str]) -> JsonObject:
    return {
        "kind": "chord",
        "note_value": "half",
        "dots": 0,
        "notes": [sample_chord_note_output(pitch=pitch) for pitch in pitches],
    }


def sample_voice_output(*, voice_number: int, events: Sequence[JsonValue]) -> JsonObject:
    return {"voice_number": voice_number, "stem_direction": None, "events": list(events)}


def sample_voiced_measure_output(*, voices: Sequence[JsonValue]) -> JsonObject:
    return {
        "printed_number": None,
        "time_signature": None,
        "key_signature": None,
        "clef": None,
        "multi_measure_rest_count": None,
        "box": sample_box(),
        "confidence": 0.95,
        "voices": list(voices),
    }


def sample_two_voice_measure_output() -> JsonObject:
    upper_voice = sample_voice_output(voice_number=1, events=[sample_note_output()])
    lower_voice = sample_voice_output(voice_number=2, events=[sample_note_output()])
    return sample_voiced_measure_output(voices=[upper_voice, lower_voice])


def sample_voiced_page_output(*, measures: Sequence[JsonValue]) -> JsonObject:
    """A page with one system of one staff, which holds the given measures."""
    staff = sample_staff_output(system_number=1, staff_number=1, measures=measures)
    return sample_multi_staff_page_output(staves=[staff])


def validated_voiced(page_output: JsonObject) -> VoicedPageOutput:
    return VoicedPageOutput.model_validate(page_output)


def sample_one_voice_measure_output(*, events: Sequence[JsonValue]) -> JsonObject:
    voice = sample_voice_output(voice_number=1, events=events)
    return sample_voiced_measure_output(voices=[voice])


def sample_one_note_voiced_page() -> JsonObject:
    measure = sample_one_voice_measure_output(events=[sample_note_output()])
    return sample_voiced_page_output(measures=[measure])


def as_marked_output(page_output: JsonObject) -> JsonObject:
    """The same page in the shape the app reads (schema 5), with no marks."""
    marked_output = copy.deepcopy(page_output)
    for staff in _objects(marked_output["staves"]):
        for measure in _objects(staff["measures"]):
            measure["directions"] = []
            for voice in _objects(measure["voices"]):
                voice["marks"] = []
    return marked_output


def _objects(value: JsonValue) -> list[JsonObject]:
    assert isinstance(value, list)
    objects = [item for item in value if isinstance(item, dict)]
    assert len(objects) == len(value)
    return objects


def validated_marked(page_output: JsonObject) -> MarkedPageOutput:
    """Validate a page of schema 4 as the schema 5 page it stands for."""
    return MarkedPageOutput.model_validate(as_marked_output(page_output))

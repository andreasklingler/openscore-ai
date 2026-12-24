"""Small, valid survey outputs for tests, built as JSON-like data so tests can break one field."""

from collections.abc import Sequence

from pydantic import JsonValue

from app.llm.survey.output_schema import (
    SheetSurveyOutput,
)

type JsonObject = dict[str, JsonValue]


def sample_voice_performer(*, voice_type: str | None) -> JsonObject:
    return {"performer_kind": "voice", "voice_type": voice_type}


def sample_instrument_performer(*, instrument: str) -> JsonObject:
    return {"performer_kind": "instrument", "instrument": instrument}


def sample_survey_staff(*, staff_number: int, performers: Sequence[JsonValue]) -> JsonObject:
    return {
        "staff_number": staff_number,
        "printed_label": None,
        "performers": list(performers),
        "brace_group": None,
        "is_pedal": False,
        "clef": "treble",
        "confidence": 0.9,
    }


def sample_organ_staff(*, staff_number: int, brace_group: int | None) -> JsonObject:
    organ = sample_instrument_performer(instrument="organ")
    staff = sample_survey_staff(staff_number=staff_number, performers=[organ])
    staff["brace_group"] = brace_group
    return staff


def sample_organ_pedal_staff(*, staff_number: int) -> JsonObject:
    staff = sample_organ_staff(staff_number=staff_number, brace_group=None)
    staff["is_pedal"] = True
    staff["clef"] = "bass"
    return staff


def sample_survey_output(*, staves: Sequence[JsonValue]) -> JsonObject:
    return {
        "title": None,
        "composer": None,
        "date_text": None,
        "staves": list(staves),
        "features": {
            "has_lyrics": True,
            "has_dynamics": False,
            "has_two_voices_on_a_staff": True,
            "has_chords": False,
            "lyrics_language": None,
        },
    }


def validated_survey(survey_output: JsonObject) -> SheetSurveyOutput:
    return SheetSurveyOutput.model_validate(survey_output)

import pytest
from pydantic import JsonValue, ValidationError

from app.llm.transcription.schemas.voiced_output_schema import (
    voiced_page_json_schema,
)
from tests.unit.llm.transcription.sample_outputs import (
    JsonObject,
    sample_note_output,
    sample_rest_output,
)
from tests.unit.llm.transcription.sample_voiced_outputs import (
    sample_chord_note_output,
    sample_chord_output,
    sample_two_voice_measure_output,
    sample_voice_output,
    sample_voiced_measure_output,
    sample_voiced_page_output,
    validated_voiced,
)
from tests.unit.llm.transcription.strict_mode import strict_mode_problems


def test_two_voices_and_a_chord_are_accepted() -> None:
    chord_voice = sample_voice_output(
        voice_number=1, events=[sample_chord_output(pitches=["C4", "E4"])]
    )
    measures = [
        sample_two_voice_measure_output(),
        sample_voiced_measure_output(voices=[chord_voice]),
    ]

    output = validated_voiced(sample_voiced_page_output(measures=measures))

    assert len(output.staves[0].measures[0].voices) == 2


def test_chord_of_one_note_is_rejected() -> None:
    voice = sample_voice_output(voice_number=1, events=[sample_chord_output(pitches=["C4"])])
    measure = sample_voiced_measure_output(voices=[voice])

    with pytest.raises(ValidationError, match="at least 2"):
        validated_voiced(sample_voiced_page_output(measures=[measure]))


@pytest.mark.parametrize("voice_numbers", [[2], [1, 1]])
def test_voices_not_numbered_from_one_are_rejected(voice_numbers: list[int]) -> None:
    voices = [sample_voice_output(voice_number=number, events=[]) for number in voice_numbers]
    measure = sample_voiced_measure_output(voices=voices)

    with pytest.raises(ValidationError, match="voice numbers"):
        validated_voiced(sample_voiced_page_output(measures=[measure]))


def test_multi_measure_rest_with_a_note_is_rejected() -> None:
    voice = sample_voice_output(voice_number=1, events=[sample_note_output()])
    measure = sample_voiced_measure_output(voices=[voice])
    measure["multi_measure_rest_count"] = 3

    with pytest.raises(ValidationError, match="multi-measure rest"):
        validated_voiced(sample_voiced_page_output(measures=[measure]))


def test_multi_measure_rest_in_one_voice_is_accepted() -> None:
    full_measure_rest = sample_rest_output() | {"is_full_measure": True}
    voice = sample_voice_output(voice_number=1, events=[full_measure_rest])
    measure = sample_voiced_measure_output(voices=[voice])
    measure["multi_measure_rest_count"] = 3

    output = validated_voiced(sample_voiced_page_output(measures=[measure]))

    assert output.staves[0].measures[0].multi_measure_rest_count == 3


def test_json_schema_follows_openai_strict_mode() -> None:
    assert strict_mode_problems(schema=dict(voiced_page_json_schema())) == []


def test_rest_alternative_of_a_chord_note_is_rejected() -> None:
    chord_note = sample_chord_note_output(pitch="C4")
    rest_alternative: JsonObject = {
        "kind": "rest",
        "note_value": "half",
        "dots": 0,
        "is_full_measure": False,
        "confidence": 0.2,
    }
    chord = sample_chord_output(pitches=["E4", "G4"])
    note_with_rest_alternative = sample_chord_note_output(pitch="C4")
    note_with_rest_alternative["alternatives"] = [rest_alternative]
    notes: list[JsonValue] = [note_with_rest_alternative, chord_note]
    chord["notes"] = notes
    voice = sample_voice_output(voice_number=1, events=[chord])
    measure = sample_voiced_measure_output(voices=[voice])

    with pytest.raises(ValidationError, match="Input should be 'note'"):
        validated_voiced(sample_voiced_page_output(measures=[measure]))

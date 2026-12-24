import pytest
from pydantic import ValidationError

from app.llm.transcription.schemas.voiced_output_schema import voiced_page_json_schema
from tests.unit.llm.transcription.sample_voiced_outputs import (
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


@pytest.mark.parametrize("voice_numbers", [[2], [1, 1]])
def test_voices_not_numbered_from_one_are_rejected(voice_numbers: list[int]) -> None:
    voices = [sample_voice_output(voice_number=number, events=[]) for number in voice_numbers]
    measure = sample_voiced_measure_output(voices=voices)

    with pytest.raises(ValidationError, match="voice numbers"):
        validated_voiced(sample_voiced_page_output(measures=[measure]))


def test_json_schema_follows_openai_strict_mode() -> None:
    assert strict_mode_problems(schema=dict(voiced_page_json_schema())) == []

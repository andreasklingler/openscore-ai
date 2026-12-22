"""Schema version 5 and prompt v5: the reading with marks."""

import pytest
from pydantic import ValidationError

from app.domain.score.articulation import Articulation
from app.domain.score.directions import Dynamic
from app.llm.prompt_files import load_prompt_instructions
from app.llm.transcription.marked_output_schema import (
    MARKED_PROMPT_VERSION,
    MarkedPageOutput,
    MarkKind,
    marked_page_json_schema,
)
from tests.unit.llm.transcription.sample_marked_outputs import (
    sample_marked_page_output,
    sample_marked_voice_output,
)
from tests.unit.llm.transcription.sample_outputs import (
    JsonObject,
    sample_note_output,
    sample_rest_output,
)
from tests.unit.llm.transcription.strict_mode import strict_mode_problems


def test_marks_and_every_kind_of_direction_are_accepted() -> None:
    voice = sample_marked_voice_output(
        events=[sample_note_output()], marks=[{"event_number": 1, "mark": "slur_start"}]
    )
    directions: list[JsonObject] = [
        {"kind": "dynamic", "event_number": 1, "dynamic": "mf"},
        {"kind": "words", "event_number": 1, "text": "Langsam"},
        {"kind": "rehearsal", "event_number": 1, "text": "E"},
        {"kind": "clef_change", "event_number": 2, "clef": "bass"},
    ]

    output = MarkedPageOutput.model_validate(
        sample_marked_page_output(voice=voice, directions=directions)
    )

    measure = output.staves[0].measures[0]
    assert measure.voices[0].marks[0].mark is MarkKind.SLUR_START
    assert [direction.kind for direction in measure.directions] == [
        "dynamic",
        "words",
        "rehearsal",
        "clef_change",
    ]


def test_a_mark_before_the_first_event_is_rejected() -> None:
    voice = sample_marked_voice_output(
        events=[sample_note_output()], marks=[{"event_number": 0, "mark": "accent"}]
    )

    with pytest.raises(ValidationError, match="event_number"):
        MarkedPageOutput.model_validate(sample_marked_page_output(voice=voice, directions=[]))


def test_a_mark_past_the_last_event_is_accepted() -> None:
    voice = sample_marked_voice_output(
        events=[sample_note_output()], marks=[{"event_number": 9, "mark": "accent"}]
    )
    page = sample_marked_page_output(voice=voice, directions=[])

    output = MarkedPageOutput.model_validate(page)

    assert output.staves[0].measures[0].voices[0].marks[0].event_number == 9


def test_a_clef_change_at_the_first_event_is_rejected() -> None:
    voice = sample_marked_voice_output(events=[sample_note_output()], marks=[])
    directions: list[JsonObject] = [{"kind": "clef_change", "event_number": 1, "clef": "bass"}]

    with pytest.raises(ValidationError, match="event_number"):
        MarkedPageOutput.model_validate(
            sample_marked_page_output(voice=voice, directions=directions)
        )


def test_voice_two_without_voice_one_is_rejected() -> None:
    voice = sample_marked_voice_output(events=[], marks=[]) | {"voice_number": 2}

    with pytest.raises(ValidationError, match="voice numbers"):
        MarkedPageOutput.model_validate(sample_marked_page_output(voice=voice, directions=[]))


def test_multi_measure_rest_with_a_note_is_rejected() -> None:
    voice = sample_marked_voice_output(events=[sample_note_output()], marks=[])
    page = sample_marked_page_output(voice=voice, directions=[], multi_measure_rest_count=3)

    with pytest.raises(ValidationError, match="multi-measure rest"):
        MarkedPageOutput.model_validate(page)


def test_multi_measure_rest_with_one_full_measure_rest_is_accepted() -> None:
    full_measure_rest = sample_rest_output() | {"is_full_measure": True}
    voice = sample_marked_voice_output(events=[full_measure_rest], marks=[])
    page = sample_marked_page_output(voice=voice, directions=[], multi_measure_rest_count=3)

    output = MarkedPageOutput.model_validate(page)

    assert output.staves[0].measures[0].multi_measure_rest_count == 3


def test_json_schema_follows_openai_strict_mode() -> None:
    assert strict_mode_problems(schema=dict(marked_page_json_schema())) == []


def test_every_articulation_of_the_score_model_can_be_read() -> None:
    assert {articulation.value for articulation in Articulation} <= {
        kind.value for kind in MarkKind
    }


@pytest.mark.parametrize("value", [*(kind.value for kind in MarkKind), *(d.value for d in Dynamic)])
def test_the_prompt_names_every_mark_and_dynamic(value: str) -> None:
    prompt = load_prompt_instructions(prompt_version=MARKED_PROMPT_VERSION)

    assert f"`{value}`" in prompt

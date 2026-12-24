"""A page of notes with its marks (schema 5), and the marks the prompt asks for."""

import pytest
from pydantic import ValidationError

from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.directions import Dynamic
from app.llm.calls.prompt_files import load_prompt_instructions
from app.llm.transcription.marks.marks_request import MARKS_PROMPT_VERSION
from app.llm.transcription.schemas.marked_output_schema import MarkedPageOutput, MarkKind
from tests.unit.llm.transcription.sample_marked_outputs import (
    sample_marked_page_output,
    sample_marked_voice_output,
)
from tests.unit.llm.transcription.sample_outputs import (
    JsonObject,
    sample_note_output,
)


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


def test_every_articulation_of_the_score_model_can_be_read() -> None:
    assert {articulation.value for articulation in Articulation} <= {
        kind.value for kind in MarkKind
    }


@pytest.mark.parametrize("value", [*(kind.value for kind in MarkKind), *(d.value for d in Dynamic)])
def test_the_prompt_names_every_mark_and_dynamic(value: str) -> None:
    prompt = load_prompt_instructions(prompt_version=MARKS_PROMPT_VERSION)

    assert f"`{value}`" in prompt

"""Tests for reading a marks answer in the short format."""

import json

import pytest

from app.domain.score.marks.jumps import JumpInstruction
from app.llm.calls.errors import InvalidLlmOutputError
from app.llm.transcription.marks.marks_output_schema import MarksMeasureOutput
from app.llm.transcription.marks.marks_stage import marks_answer_from_text
from app.llm.transcription.marks.short_marks_schema import short_marks_page_json_schema
from tests.unit.llm.transcription.strict_mode import strict_mode_problems


def short_marks_text(
    *, voices: tuple[str, ...] = (), directions: tuple[str, ...] = (), signs: str = ""
) -> str:
    """An answer about the second measure of the top staff."""
    measure = {
        "place": "1.1.2",
        "voices": list(voices),
        "directions": list(directions),
        "signs": signs,
    }
    return json.dumps({"measures": [measure]})


def measure_of(answer_text: str) -> MarksMeasureOutput:
    (measure,) = marks_answer_from_text(answer_text, is_short=True).output.measures
    return measure


def test_marks_and_tuplets_are_read_for_their_voice() -> None:
    measure = measure_of(short_marks_text(voices=("", "1:accent+slur_start 2-4:3/2")))

    (voice,) = measure.voices
    assert (measure.system_number, measure.staff_number, measure.measure_number) == (1, 1, 2)
    assert voice.voice_number == 2
    assert [(mark.event_number, mark.mark.value) for mark in voice.marks] == [
        (1, "accent"),
        (1, "slur_start"),
    ]
    assert [(tuplet.first_event_number, tuplet.actual_notes) for tuplet in voice.tuplets] == [
        (2, 3)
    ]


def test_directions_keep_words_with_spaces() -> None:
    directions = ("1 dynamic mf", "3 words sehr langsam", "2 clef_change bass")

    measure = measure_of(short_marks_text(directions=directions))

    assert [direction.kind for direction in measure.directions] == [
        "dynamic",
        "words",
        "clef_change",
    ]
    assert measure.directions[1].model_dump()["text"] == "sehr langsam"


def test_signs_say_how_the_measure_repeats_and_jumps() -> None:
    measure = measure_of(short_marks_text(signs="repeat_end ending:1 double da_capo_al_fine"))

    assert (measure.repeat.ends_repeat, measure.repeat.ending_numbers) == (True, (1,))
    assert measure.signs.closing_bar_line == "double"
    assert measure.signs.jump is JumpInstruction.DA_CAPO_AL_FINE
    assert not measure.signs.has_segno


def test_one_part_that_is_not_understood_is_left_out() -> None:
    measure = measure_of(short_marks_text(voices=("1:staccato 2:sparkle",)))

    assert [mark.event_number for mark in measure.voices[0].marks] == [1]


def test_an_answer_with_many_such_parts_is_rejected() -> None:
    with pytest.raises(InvalidLlmOutputError):
        marks_answer_from_text(short_marks_text(voices=("x y z",)), is_short=True)


def test_the_short_marks_schema_meets_openai_strict_mode_rules() -> None:
    assert strict_mode_problems(schema=dict(short_marks_page_json_schema())) == []


def test_every_sign_the_prompt_names_is_understood() -> None:
    signs = "repeat_start repeat_end ending:1 ending:2 final segno coda to_coda fine dal_segno"

    measure = measure_of(short_marks_text(signs=signs))

    assert measure.repeat.ending_numbers == (1, 2)
    assert (measure.signs.has_segno, measure.signs.starts_coda) == (True, True)
    assert (measure.signs.leaves_for_coda, measure.signs.ends_at_fine) == (True, True)


def test_a_badly_written_ending_does_not_cost_the_rest_of_the_measure() -> None:
    measure = measure_of(short_marks_text(voices=("1:accent+sparkle",), signs="ending:1,2"))

    assert [mark.mark.value for mark in measure.voices[0].marks] == ["accent"]
    assert measure.repeat.ending_numbers == ()


def test_every_part_of_a_measure_without_a_place_counts_as_lost() -> None:
    measure = {
        "place": "x",
        "voices": ["1:accent 2:accent 3:accent"],
        "directions": [],
        "signs": "",
    }

    with pytest.raises(InvalidLlmOutputError):
        marks_answer_from_text(json.dumps({"measures": [measure]}), is_short=True)

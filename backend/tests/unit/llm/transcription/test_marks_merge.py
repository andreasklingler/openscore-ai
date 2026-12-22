from app.llm.transcription.marks_merge import marked_output_of_notes_and_marks
from app.llm.transcription.marks_output_schema import MarksPageOutput, marks_page_json_schema
from app.llm.transcription.marks_request import notes_listing
from tests.unit.llm.survey.sample_outputs import JsonObject
from tests.unit.llm.transcription.sample_voiced_outputs import (
    sample_one_note_voiced_page,
    validated_voiced,
)
from tests.unit.llm.transcription.strict_mode import strict_mode_problems


def marks_of_one_measure(*, measure_number: int, voice_number: int) -> MarksPageOutput:
    measure: JsonObject = {
        "system_number": 1,
        "staff_number": 1,
        "measure_number": measure_number,
        "voices": [
            {"voice_number": voice_number, "marks": [{"event_number": 1, "mark": "staccato"}]}
        ],
        "directions": [{"kind": "dynamic", "event_number": 1, "dynamic": "mf"}],
    }
    return MarksPageOutput.model_validate({"measures": [measure]})


def test_marks_are_put_on_the_measure_and_voice_they_name() -> None:
    notes = validated_voiced(sample_one_note_voiced_page())
    marks = marks_of_one_measure(measure_number=1, voice_number=1)

    merged = marked_output_of_notes_and_marks(notes=notes, marks=marks)

    measure = merged.staves[0].measures[0]
    assert [mark.mark for mark in measure.voices[0].marks] == ["staccato"]
    assert [direction.kind for direction in measure.directions] == ["dynamic"]


def test_marks_for_a_voice_or_measure_the_notes_do_not_have_are_dropped() -> None:
    notes = validated_voiced(sample_one_note_voiced_page())

    other_voice = marked_output_of_notes_and_marks(
        notes=notes, marks=marks_of_one_measure(measure_number=1, voice_number=2)
    )
    other_measure = marked_output_of_notes_and_marks(
        notes=notes, marks=marks_of_one_measure(measure_number=2, voice_number=1)
    )

    assert other_voice.staves[0].measures[0].voices[0].marks == ()
    assert other_measure.staves[0].measures[0].directions == ()


def test_the_listing_numbers_every_measure_and_event() -> None:
    notes = validated_voiced(sample_one_note_voiced_page())

    listing = notes_listing(notes)

    assert "system_number 1, staff_number 1" in listing
    assert "- measure_number 1: voice 1: 1 " in listing


def test_the_marks_schema_is_strict() -> None:
    assert strict_mode_problems(schema=dict(marks_page_json_schema())) == []

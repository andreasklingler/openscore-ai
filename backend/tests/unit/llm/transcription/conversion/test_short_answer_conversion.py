"""Tests for turning a short answer into the page output."""

import json
from dataclasses import replace

import pytest

from app.domain.score.basics.duration import (
    NoteValue,
)
from app.llm.calls.call_provenance import (
    LlmCallProvenance,
)
from app.llm.calls.client import (
    ImageDetail,
    LlmProvider,
    PromptVersion,
)
from app.llm.calls.errors import (
    InvalidLlmOutputError,
)
from app.llm.transcription.conversion.short_answer_conversion import (
    voiced_output_from_short_answer,
)
from app.llm.transcription.notes.stage import (
    StoredTranscription,
    page_answer_from_text,
)
from app.llm.transcription.notes.stored_results import (
    transcription_record_from_result,
    transcription_result_from_record,
)
from app.llm.transcription.notes.voiced_request import (
    SHORT_PROMPT_VERSION,
    voiced_llm_request_for_page,
)
from app.llm.transcription.schemas.output_schema import (
    NoteOutput,
    RestOutput,
)
from app.llm.transcription.schemas.short_answer_schema import (
    SHORT_SCHEMA_VERSION,
    ShortPageOutput,
    short_page_json_schema,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    ChordOutput,
    VoicedEventOutput,
    VoicedMeasureOutput,
)
from tests.support.sample_transcriptions import CALLED_AT, sample_cache_key
from tests.unit.llm.transcription.notes.test_voiced_request import page_request
from tests.unit.llm.transcription.strict_mode import strict_mode_problems


def short_answer_text(*voices: str) -> str:
    """One staff with one measure holding these voices."""
    measure = {
        "printed_number": "1",
        "time_signature": "4/4",
        "key_fifths": -1,
        "clef": "treble",
        "multi_measure_rest_count": 1,
        "box": [500, 100, 700, 130],
        "voices": list(voices),
    }
    staff = {"system_number": 1, "staff_number": 1, "part_label": "S.", "measures": [measure]}
    page = {"title": None, "composer": None, "date_text": None, "staves": [staff]}
    return json.dumps(page)


def measure_of(answer_text: str) -> VoicedMeasureOutput:
    answer = ShortPageOutput.model_validate_json(answer_text)
    return voiced_output_from_short_answer(answer).staves[0].measures[0]


def events_of(voice: str) -> tuple[VoicedEventOutput, ...]:
    return measure_of(short_answer_text(voice)).voices[0].events


def test_a_note_keeps_its_pitch_length_tie_and_box() -> None:
    (note,) = events_of("Bb4~:4.@510,100,529,112")

    assert isinstance(note, NoteOutput)
    assert (note.pitch, note.note_value, note.dots, note.tied_to_next) == (
        "Bb4",
        NoteValue.QUARTER,
        1,
        True,
    )
    assert (note.box.x0, note.box.y1, note.confidence) == (0.51, 0.112, 0.95)


def test_rests_say_whether_they_fill_the_measure() -> None:
    first, second = events_of("r:8 R:1")

    assert isinstance(first, RestOutput)
    assert isinstance(second, RestOutput)
    assert (first.is_full_measure, second.is_full_measure) == (False, True)
    # Without a box of its own an event takes the measure's.
    assert (first.box.x0, first.box.x1) == (0.5, 0.7)


def test_a_chord_shares_its_box() -> None:
    (chord,) = events_of("C4+E4:2@510,100,529,112")

    assert isinstance(chord, ChordOutput)
    assert [note.pitch for note in chord.notes] == ["C4", "E4"]
    assert chord.notes[0].box == chord.notes[1].box


def test_an_unsure_event_carries_its_other_readings() -> None:
    (note,) = events_of("A4:8@606,97,617,120?|G4:8|r:8")

    assert isinstance(note, NoteOutput)
    assert note.confidence == 0.5
    assert [alternative.kind for alternative in note.alternatives] == ["note", "rest"]


def test_a_natural_written_as_n_is_the_plain_letter() -> None:
    (note,) = events_of("Gn4:4")

    assert isinstance(note, NoteOutput)
    assert note.pitch == "G4"


def test_the_measure_fields_are_read_from_their_short_form() -> None:
    answer = ShortPageOutput.model_validate_json(short_answer_text("R:1", "R:1"))

    measure = voiced_output_from_short_answer(answer).staves[0].measures[0]

    assert measure.time_signature is not None
    assert (measure.time_signature.beats, measure.time_signature.beat_unit) == (4, 4)
    assert measure.key_signature is not None
    assert measure.key_signature.fifths == -1
    assert measure.multi_measure_rest_count is None
    assert [voice.voice_number for voice in measure.voices] == [1, 2]


def test_one_unreadable_event_marks_its_measure_as_doubtful() -> None:
    voice = " ".join(["C4:8"] * 30 + ["what"])
    answer = ShortPageOutput.model_validate_json(short_answer_text(voice))

    measure = voiced_output_from_short_answer(answer).staves[0].measures[0]

    assert len(measure.voices[0].events) == 30
    assert measure.confidence == 0.0


def test_an_answer_with_many_unreadable_events_is_rejected() -> None:
    answer = ShortPageOutput.model_validate_json(short_answer_text("C4:4 X9:4 C4:3 what"))

    with pytest.raises(InvalidLlmOutputError):
        voiced_output_from_short_answer(answer)


def test_the_answer_is_read_in_the_format_that_was_asked_for() -> None:
    answer = page_answer_from_text(short_answer_text("C4:1"), short_answers=True)

    assert answer.short_answer is not None
    with pytest.raises(InvalidLlmOutputError):
        page_answer_from_text(short_answer_text("C4:1"), short_answers=False)


def test_short_answers_are_asked_with_their_own_prompt_and_schema() -> None:
    long_request = page_request(page_layout=None)
    settings = replace(long_request.settings, short_answers=True)

    request = voiced_llm_request_for_page(page_request=replace(long_request, settings=settings))

    assert request.prompt_version == PromptVersion("transcription/v6")
    assert request.output_schema_name == "short_page_transcription"
    assert "HEADS:LENGTH" in request.instructions
    assert "## Boxes" not in request.instructions


def test_a_stored_short_answer_is_converted_again_when_reused() -> None:
    answer = page_answer_from_text(short_answer_text("C4:1"), short_answers=True)
    result = StoredTranscription(
        output=answer.output,
        schema_version=SHORT_SCHEMA_VERSION,
        provenance=LlmCallProvenance(
            provider=LlmProvider.OPENAI,
            model="gpt-test",
            prompt_version=SHORT_PROMPT_VERSION,
            timestamp=CALLED_AT,
            input_tokens=1,
            output_tokens=1,
        ),
        short_answer=answer.short_answer,
    )
    cache_key = replace(
        sample_cache_key(), prompt_version=SHORT_PROMPT_VERSION, schema_version=SHORT_SCHEMA_VERSION
    )

    record = transcription_record_from_result(cache_key=cache_key, result=result)
    reused = transcription_result_from_record(record=record)

    assert "C4:1" in record.output_json
    assert reused.output == answer.output
    assert reused.short_answer == answer.short_answer


@pytest.mark.parametrize(("sign", "beats"), [("C", 4), ("¢", 2)])
def test_common_and_cut_time_signs_are_read(sign: str, beats: int) -> None:
    measure = measure_of(short_answer_text("C4:1").replace('"4/4"', json.dumps(sign)))

    assert measure.time_signature is not None
    assert measure.time_signature.beats == beats


def test_a_time_signature_that_is_not_understood_makes_the_measure_doubtful() -> None:
    measure = measure_of(short_answer_text("C4:1").replace('"4/4"', '"four"'))

    assert measure.time_signature is None
    assert measure.confidence == 0.0


def test_a_third_voice_is_left_out_and_makes_the_measure_doubtful() -> None:
    measure = measure_of(short_answer_text("C4:1", "E4:1", "G4:1"))

    assert len(measure.voices) == 2
    assert measure.confidence == 0.0


@pytest.mark.parametrize("voice", ["D4:4@-1,2,3,4|E4", "D4:4@1,2,3?|E4", "D4:4@--1,2,3,4|E4"])
def test_a_bad_box_or_other_reading_does_not_lose_the_note(voice: str) -> None:
    (note,) = events_of(voice)

    assert isinstance(note, NoteOutput)
    assert (note.pitch, note.alternatives) == ("D4", ())


def test_a_box_is_put_in_order_and_kept_on_the_page() -> None:
    (note,) = events_of("C4:4@900,2000,100,50")

    assert isinstance(note, NoteOutput)
    assert (note.box.x0, note.box.y0, note.box.x1, note.box.y1) == (0.1, 0.05, 0.9, 1.0)


def test_an_unsure_chord_is_unsure_in_every_note() -> None:
    (chord,) = events_of("C4+E4:2?")

    assert isinstance(chord, ChordOutput)
    assert {note.confidence for note in chord.notes} == {0.5}


def test_the_short_schema_meets_openai_strict_mode_rules() -> None:
    assert strict_mode_problems(schema=dict(short_page_json_schema())) == []


@pytest.mark.parametrize("short_answers", [True, False])
def test_the_ledger_line_rule_and_full_size_image_are_asked_for_when_switched_on(
    *,
    short_answers: bool,
) -> None:
    plain_request = page_request(page_layout=None)
    settings = replace(
        plain_request.settings,
        short_answers=short_answers,
        ledger_line_rule=True,
        full_size_images=True,
    )

    request = voiced_llm_request_for_page(page_request=replace(plain_request, settings=settings))

    assert request.prompt_version.endswith("+ledger-lines-v1+full-size")
    assert request.page_image.detail is ImageDetail.ORIGINAL
    assert "## Notes above and below the staff" in request.instructions


def test_the_ledger_line_rule_comes_before_the_short_answer_format() -> None:
    plain_request = page_request(page_layout=None)
    settings = replace(plain_request.settings, short_answers=True, ledger_line_rule=True)

    request = voiced_llm_request_for_page(page_request=replace(plain_request, settings=settings))

    instructions = request.instructions
    assert instructions.index("## Notes above and below the staff") < instructions.index(
        "## How to write the answer"
    )


def test_neither_the_rule_nor_the_full_size_image_is_asked_for_by_default() -> None:
    request = voiced_llm_request_for_page(page_request=page_request(page_layout=None))

    assert "## Notes above and below the staff" not in request.instructions
    assert request.page_image.detail is ImageDetail.HIGH

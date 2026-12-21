import pytest

from app.domain.score.duration import Duration, NoteValue
from app.domain.score.element_id import element_id_from_text
from app.domain.score.events import Note, Rest
from app.domain.score.pitch import Pitch, Step
from app.domain.score.provenance import (
    AlternativeReading,
    BoundingBox,
    NoteReading,
    RestReading,
)
from app.domain.score.signatures import Clef, KeySignature, StaffClef, TimeSignature
from app.llm.transcription.output_schema import BoundingBoxOutput
from app.llm.transcription.page_conversion import (
    UnconvertibleAiOutputError,
    pitch_from_text,
    require_ai_output_converts,
    transcribed_page_from_ai_output,
)
from tests.unit.llm.transcription.sample_outputs import (
    JsonObject,
    sample_measure_output,
    sample_note_output,
    sample_one_note_page,
    sample_page_output,
    sample_rest_output,
    validated,
)

PART_ID = element_id_from_text("P1")


def test_page_number_and_measures_come_from_the_output() -> None:
    measures = [sample_measure_output(events=[]), sample_measure_output(events=[])]
    output = validated(sample_page_output(measures=measures))

    page = transcribed_page_from_ai_output(output=output, page_number=3, part_id=PART_ID)

    assert page.page_number == 3
    assert len(page.measures) == 2


def test_page_without_measures_becomes_an_empty_page() -> None:
    output = validated(sample_page_output(measures=[]))

    page = transcribed_page_from_ai_output(output=output, page_number=1, part_id=PART_ID)

    assert page.measures == ()


def test_measure_ids_count_measures_on_the_page() -> None:
    measures = [sample_measure_output(events=[]), sample_measure_output(events=[])]
    output = validated(sample_page_output(measures=measures))

    page = transcribed_page_from_ai_output(output=output, page_number=3, part_id=PART_ID)

    assert [measure.element_id for measure in page.measures] == ["P1-pg3-m1", "P1-pg3-m2"]


def test_event_ids_count_events_in_voice_one() -> None:
    measure = sample_measure_output(events=[sample_note_output(), sample_rest_output()])
    output = validated(sample_page_output(measures=[sample_measure_output(events=[]), measure]))

    page = transcribed_page_from_ai_output(output=output, page_number=3, part_id=PART_ID)

    event_ids = [event.element_id for event in page.measures[1].voices[0].events]
    assert event_ids == ["P1-pg3-m2-v1-e1", "P1-pg3-m2-v1-e2"]


def test_all_events_go_into_voice_one_on_staff_one() -> None:
    measure = sample_measure_output(events=[sample_note_output(), sample_rest_output()])
    output = validated(sample_page_output(measures=[measure]))

    page = transcribed_page_from_ai_output(output=output, page_number=1, part_id=PART_ID)

    voices = page.measures[0].voices
    assert len(voices) == 1
    assert voices[0].voice_number == 1
    assert voices[0].staff_number == 1


def test_note_keeps_pitch_duration_tie_and_provenance() -> None:
    note_output = sample_note_output()
    note_output["dots"] = 1
    note_output["tied_to_next"] = True
    output = validated(sample_page_output(measures=[sample_measure_output(events=[note_output])]))

    page = transcribed_page_from_ai_output(output=output, page_number=2, part_id=PART_ID)

    note = page.measures[0].voices[0].events[0]
    assert isinstance(note, Note)
    assert note.pitch == Pitch(step=Step.F, alteration=1, octave=4)
    assert note.duration == Duration(note_value=NoteValue.QUARTER, dots=1)
    assert note.tied_to_next is True
    assert note.provenance.page_number == 2
    assert note.provenance.bounding_box == BoundingBox(x0=0.1, y0=0.2, x1=0.3, y1=0.4)
    assert note.provenance.confidence == 0.9


def test_rest_keeps_duration_and_full_measure_flag() -> None:
    rest_output = sample_rest_output()
    rest_output["is_full_measure"] = True
    output = validated(sample_page_output(measures=[sample_measure_output(events=[rest_output])]))

    page = transcribed_page_from_ai_output(output=output, page_number=1, part_id=PART_ID)

    rest = page.measures[0].voices[0].events[0]
    assert isinstance(rest, Rest)
    assert rest.duration == Duration(note_value=NoteValue.HALF, dots=1)
    assert rest.is_full_measure is True


def test_alternatives_become_alternative_readings() -> None:
    note_output = sample_note_output()
    note_output["alternatives"] = [
        {
            "kind": "note",
            "pitch": "Gb4",
            "note_value": "eighth",
            "dots": 0,
            "tied_to_next": True,
            "confidence": 0.3,
        },
        {
            "kind": "rest",
            "note_value": "quarter",
            "dots": 0,
            "is_full_measure": False,
            "confidence": 0.1,
        },
    ]
    output = validated(sample_page_output(measures=[sample_measure_output(events=[note_output])]))

    page = transcribed_page_from_ai_output(output=output, page_number=1, part_id=PART_ID)

    readings = page.measures[0].voices[0].events[0].provenance.alternative_readings
    assert readings == (
        AlternativeReading(
            reading=NoteReading(
                pitch=Pitch(step=Step.G, alteration=-1, octave=4),
                duration=Duration(note_value=NoteValue.EIGHTH),
                tied_to_next=True,
            ),
            confidence=0.3,
        ),
        AlternativeReading(
            reading=RestReading(duration=Duration(note_value=NoteValue.QUARTER)),
            confidence=0.1,
        ),
    )


def test_printed_signatures_and_clef_are_copied() -> None:
    measure_output = sample_measure_output(events=[])
    measure_output["printed_number"] = "12a"
    measure_output["time_signature"] = {"beats": 3, "beat_unit": 4}
    measure_output["key_signature"] = {"fifths": 2}
    measure_output["clef"] = "treble"
    output = validated(sample_page_output(measures=[measure_output]))

    page = transcribed_page_from_ai_output(output=output, page_number=1, part_id=PART_ID)

    measure = page.measures[0]
    assert measure.printed_number == "12a"
    assert measure.printed_time_signature == TimeSignature(beats=3, beat_unit=4)
    assert measure.printed_key_signature == KeySignature(fifths=2)
    assert measure.printed_clefs == (StaffClef(staff_number=1, clef=Clef.TREBLE),)


def test_measure_without_printed_signatures_has_none() -> None:
    output = validated(sample_one_note_page())

    page = transcribed_page_from_ai_output(output=output, page_number=1, part_id=PART_ID)

    measure = page.measures[0]
    assert measure.printed_number is None
    assert measure.printed_time_signature is None
    assert measure.printed_key_signature is None
    assert measure.printed_clefs == ()


def test_measure_provenance_has_box_and_confidence_without_alternatives() -> None:
    output = validated(sample_one_note_page())

    page = transcribed_page_from_ai_output(output=output, page_number=4, part_id=PART_ID)

    provenance = page.measures[0].provenance
    assert provenance.page_number == 4
    assert provenance.confidence == 0.95
    assert provenance.alternative_readings == ()


@pytest.mark.parametrize(
    ("pitch_text", "expected_pitch"),
    [
        ("C4", Pitch(step=Step.C, alteration=0, octave=4)),
        ("F#4", Pitch(step=Step.F, alteration=1, octave=4)),
        ("C##5", Pitch(step=Step.C, alteration=2, octave=5)),
        ("Bb3", Pitch(step=Step.B, alteration=-1, octave=3)),
        ("Ebb0", Pitch(step=Step.E, alteration=-2, octave=0)),
    ],
)
def test_pitch_text_is_parsed_into_step_alteration_and_octave(
    pitch_text: str, expected_pitch: Pitch
) -> None:
    assert pitch_from_text(pitch_text) == expected_pitch


def test_malformed_pitch_text_is_a_programming_error() -> None:
    with pytest.raises(ValueError, match="Not a pitch"):
        pitch_from_text("H4")


def test_an_output_that_matches_the_schema_converts() -> None:
    require_ai_output_converts(validated(sample_one_note_page()))


def test_an_output_the_score_model_rejects_fails_the_check_without_its_values() -> None:
    output = validated(sample_one_note_page())
    # Built without validation: a box whose left edge is right of its right edge.
    inverted_box = BoundingBoxOutput.model_construct(x0=0.75, y0=0.1, x1=0.25, y1=0.3)
    broken_measure = output.measures[0].model_copy(update={"box": inverted_box})
    broken_output = output.model_copy(update={"measures": (broken_measure,)})

    with pytest.raises(UnconvertibleAiOutputError) as raised:
        require_ai_output_converts(broken_output)

    assert "0.75" not in str(raised.value)
    assert raised.value.__cause__ is None


def multi_measure_rest_measure(*, rest_count: int) -> JsonObject:
    full_measure_rest = sample_rest_output()
    full_measure_rest["is_full_measure"] = True
    measure_output = sample_measure_output(events=[full_measure_rest])
    measure_output["multi_measure_rest_count"] = rest_count
    return measure_output


def test_multi_measure_rest_becomes_that_many_measures_of_one_full_measure_rest() -> None:
    measures = [
        sample_measure_output(events=[sample_note_output()]),
        multi_measure_rest_measure(rest_count=3),
        sample_measure_output(events=[sample_note_output()]),
    ]
    output = validated(sample_page_output(measures=measures))

    page = transcribed_page_from_ai_output(output=output, page_number=2, part_id=PART_ID)

    assert [measure.element_id for measure in page.measures] == [
        "P1-pg2-m1",
        "P1-pg2-m2",
        "P1-pg2-m3",
        "P1-pg2-m4",
        "P1-pg2-m5",
    ]
    for rest_measure in page.measures[1:4]:
        (rest,) = rest_measure.voices[0].events
        assert isinstance(rest, Rest)
        assert rest.is_full_measure
        assert rest.element_id == f"{rest_measure.element_id}-v1-e1"


def test_signatures_of_a_multi_measure_rest_stay_on_its_first_measure() -> None:
    rest_measure = multi_measure_rest_measure(rest_count=2)
    rest_measure["printed_number"] = "33"
    rest_measure["time_signature"] = {"beats": 4, "beat_unit": 4}
    rest_measure["key_signature"] = {"fifths": -1}
    rest_measure["clef"] = "treble"
    output = validated(sample_page_output(measures=[rest_measure]))

    page = transcribed_page_from_ai_output(output=output, page_number=1, part_id=PART_ID)

    first_measure, second_measure = page.measures
    assert first_measure.printed_number == "33"
    assert first_measure.printed_time_signature == TimeSignature(beats=4, beat_unit=4)
    assert first_measure.printed_key_signature == KeySignature(fifths=-1)
    assert first_measure.printed_clefs == (StaffClef(staff_number=1, clef=Clef.TREBLE),)
    assert second_measure.printed_number is None
    assert second_measure.printed_time_signature is None
    assert second_measure.printed_key_signature is None
    assert second_measure.printed_clefs == ()
    assert second_measure.provenance == first_measure.provenance


def test_page_read_without_systems_leaves_the_system_number_empty() -> None:
    output = validated(sample_one_note_page())

    page = transcribed_page_from_ai_output(output=output, page_number=1, part_id=PART_ID)

    measure = page.measures[0]
    assert measure.provenance.system_number is None
    assert measure.voices[0].events[0].provenance.system_number is None

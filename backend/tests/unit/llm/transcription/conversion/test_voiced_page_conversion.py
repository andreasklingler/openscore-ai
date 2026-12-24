from pydantic import JsonValue

from app.domain.score.basics.pitch import (
    Step,
)
from app.domain.score.model.events import (
    Chord,
    Note,
    notes_and_rests_of_event,
)
from app.domain.sheet.pages import (
    PageMeasure,
)
from app.llm.transcription.conversion.voiced_page_conversion import (
    multi_staff_page_from_voiced_output,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    VoicedPageOutput,
)
from tests.unit.llm.transcription.sample_outputs import (
    JsonObject,
    sample_multi_staff_page_output,
    sample_note_output,
    sample_rest_output,
    sample_staff_output,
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


def converted_measures(*, measures: list[JsonObject]) -> tuple[PageMeasure, ...]:
    output = validated_voiced(sample_voiced_page_output(measures=measures))
    page = multi_staff_page_from_voiced_output(output=output, page_number=3)
    return page.systems[0].staves[0].measures


def test_each_voice_gives_its_events_ids_of_that_voice() -> None:
    (measure,) = converted_measures(measures=[sample_two_voice_measure_output()])

    assert [voice.voice_number for voice in measure.voices] == [1, 2]
    event_ids = [
        element.element_id
        for voice in measure.voices
        for event in voice.events
        for element in notes_and_rests_of_event(event)
    ]
    assert event_ids == ["P1-pg3-m1-v1-e1", "P1-pg3-m1-v2-e1"]


def test_chord_notes_are_numbered_from_the_lowest_up() -> None:
    chord = sample_chord_output(pitches=["G4", "B#3", "Cb4"])
    voice = sample_voice_output(voice_number=1, events=[chord])

    (measure,) = converted_measures(measures=[sample_voiced_measure_output(voices=[voice])])

    (event,) = measure.voices[0].events
    assert isinstance(event, Chord)
    assert [(note.element_id, note.pitch.step) for note in event.notes] == [
        ("P1-pg3-m1-v1-e1-n1", Step.C),
        ("P1-pg3-m1-v1-e1-n2", Step.B),
        ("P1-pg3-m1-v1-e1-n3", Step.G),
    ]
    assert event.notes[0].provenance.confidence == 0.7
    assert event.notes[0].provenance.system_number == 1


def test_measure_without_voices_gets_an_empty_voice() -> None:
    (measure,) = converted_measures(measures=[sample_voiced_measure_output(voices=[])])

    (voice,) = measure.voices
    assert (voice.voice_number, voice.events) == (1, ())


def test_multi_measure_rest_becomes_one_measure_per_counted_measure() -> None:
    rest = sample_rest_output() | {"is_full_measure": True}
    voice = sample_voice_output(voice_number=1, events=[rest])
    measure = sample_voiced_measure_output(voices=[voice])
    measure["multi_measure_rest_count"] = 2
    measure["printed_number"] = "5"

    measures = converted_measures(measures=[measure])

    assert [(m.element_id, m.printed_number) for m in measures] == [
        ("P1-pg3-m1", "5"),
        ("P1-pg3-m2", None),
    ]


def test_voices_listed_lower_first_are_put_in_voice_order() -> None:
    voices = [sample_voice_output(voice_number=number, events=[]) for number in (2, 1)]

    (measure,) = converted_measures(measures=[sample_voiced_measure_output(voices=voices)])

    assert [voice.voice_number for voice in measure.voices] == [1, 2]


def test_chord_note_keeps_its_tie_and_alternatives() -> None:
    alternative: JsonObject = {
        "kind": "note",
        "pitch": "D4",
        "note_value": "half",
        "dots": 0,
        "tied_to_next": False,
        "confidence": 0.3,
    }
    tied_note = sample_chord_note_output(pitch="C4")
    tied_note["tied_to_next"] = True
    tied_note["alternatives"] = [alternative]
    chord = sample_chord_output(pitches=["C4", "E4"])
    notes: list[JsonValue] = [sample_chord_note_output(pitch="E4"), tied_note]
    chord["notes"] = notes
    voice = sample_voice_output(voice_number=1, events=[chord])

    (measure,) = converted_measures(measures=[sample_voiced_measure_output(voices=[voice])])

    (event,) = measure.voices[0].events
    lowest_note = notes_and_rests_of_event(event)[0]
    assert isinstance(lowest_note, Note)
    assert lowest_note.tied_to_next
    assert len(lowest_note.provenance.alternative_readings) == 1


def test_note_with_two_stems_is_a_note_of_its_own_in_each_voice() -> None:
    shared_note = sample_note_output()
    voices = [
        sample_voice_output(voice_number=1, events=[shared_note]),
        sample_voice_output(voice_number=2, events=[shared_note]),
    ]

    (measure,) = converted_measures(measures=[sample_voiced_measure_output(voices=voices)])

    upper_event, lower_event = (voice.events[0] for voice in measure.voices)
    assert isinstance(upper_event, Note)
    assert isinstance(lower_event, Note)
    assert upper_event.pitch == lower_event.pitch
    assert upper_event.element_id != lower_event.element_id


def two_voice_staves_output(*, measure_counts: list[int]) -> VoicedPageOutput:
    """One system with a staff per entry, holding that many measures of two voices."""
    staves = [
        sample_staff_output(
            system_number=1,
            staff_number=number,
            measures=[sample_two_voice_measure_output() for _ in range(measure_count)],
        )
        for number, measure_count in enumerate(measure_counts, start=1)
    ]
    return validated_voiced(sample_multi_staff_page_output(staves=staves))


def test_each_staff_gives_its_ids_its_own_number() -> None:
    page = multi_staff_page_from_voiced_output(
        output=two_voice_staves_output(measure_counts=[1, 1]), page_number=1
    )

    measures = [staff.measures[0] for staff in page.systems[0].staves]
    assert [measure.element_id for measure in measures] == ["P1-pg1-m1", "P2-pg1-m1"]
    event_ids = [
        element.element_id
        for voice in measures[1].voices
        for event in voice.events
        for element in notes_and_rests_of_event(event)
    ]
    assert event_ids == ["P2-pg1-m1-v1-e1", "P2-pg1-m1-v2-e1"]


def test_a_padded_measure_names_its_staff() -> None:
    page = multi_staff_page_from_voiced_output(
        output=two_voice_staves_output(measure_counts=[2, 1]), page_number=1
    )

    assert page.systems[0].staves[1].measures[1].element_id == "P2-pg1-m2"

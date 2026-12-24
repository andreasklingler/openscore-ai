import pytest

from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.provenance import (
    AlternativeReading,
    BoundingBox,
    NoteReading,
    RestReading,
)
from app.domain.score.basics.signatures import (
    Clef,
    KeySignature,
    StaffClef,
    TimeSignature,
)
from app.domain.score.model.events import (
    Chord,
    Note,
    Rest,
)
from app.domain.sheet.pages import (
    PageStaff,
)
from app.llm.transcription.conversion.page_conversion import (
    pitch_from_text,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    VoicedPageOutput,
)
from tests.unit.llm.transcription.sample_outputs import (
    JsonObject,
    page_from_output,
    sample_measure_output,
    sample_note_output,
    sample_one_note_page,
    sample_page_output,
    sample_rest_output,
    validated,
)


def converted_staff(*, output: VoicedPageOutput, page_number: int) -> PageStaff:
    """Convert a page of one system with one staff, and return that staff."""
    page = page_from_output(output=output, page_number=page_number)
    [system] = page.systems
    [staff] = system.staves
    return staff


def test_every_measure_comes_from_the_output() -> None:
    measures = [sample_measure_output(events=[]), sample_measure_output(events=[])]
    output = validated(sample_page_output(measures=measures))

    staff = converted_staff(output=output, page_number=3)

    assert len(staff.measures) == 2


def test_staff_without_measures_stays_empty() -> None:
    output = validated(sample_page_output(measures=[]))

    staff = converted_staff(output=output, page_number=1)

    assert staff.measures == ()


def test_measure_ids_count_measures_on_the_page() -> None:
    measures = [sample_measure_output(events=[]), sample_measure_output(events=[])]
    output = validated(sample_page_output(measures=measures))

    staff = converted_staff(output=output, page_number=3)

    assert [measure.element_id for measure in staff.measures] == ["P1-pg3-m1", "P1-pg3-m2"]


def test_event_ids_count_events_in_voice_one() -> None:
    measure = sample_measure_output(events=[sample_note_output(), sample_rest_output()])
    output = validated(sample_page_output(measures=[sample_measure_output(events=[]), measure]))

    staff = converted_staff(output=output, page_number=3)

    events = staff.measures[1].voices[0].events
    event_ids = [event.element_id for event in events if not isinstance(event, Chord)]
    assert event_ids == ["P1-pg3-m2-v1-e1", "P1-pg3-m2-v1-e2"]


def test_all_events_go_into_voice_one_on_staff_one() -> None:
    measure = sample_measure_output(events=[sample_note_output(), sample_rest_output()])
    output = validated(sample_page_output(measures=[measure]))

    staff = converted_staff(output=output, page_number=1)

    voices = staff.measures[0].voices
    assert len(voices) == 1
    assert voices[0].voice_number == 1
    assert voices[0].staff_number == 1


def test_note_keeps_pitch_duration_tie_and_provenance() -> None:
    note_output = sample_note_output()
    note_output["dots"] = 1
    note_output["tied_to_next"] = True
    output = validated(sample_page_output(measures=[sample_measure_output(events=[note_output])]))

    staff = converted_staff(output=output, page_number=2)

    note = staff.measures[0].voices[0].events[0]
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

    staff = converted_staff(output=output, page_number=1)

    rest = staff.measures[0].voices[0].events[0]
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

    staff = converted_staff(output=output, page_number=1)

    event = staff.measures[0].voices[0].events[0]
    assert not isinstance(event, Chord)
    readings = event.provenance.alternative_readings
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

    staff = converted_staff(output=output, page_number=1)

    measure = staff.measures[0]
    assert measure.printed_number == "12a"
    assert measure.printed_time_signature == TimeSignature(beats=3, beat_unit=4)
    assert measure.printed_key_signature == KeySignature(fifths=2)
    assert measure.printed_clefs == (StaffClef(staff_number=1, clef=Clef.TREBLE),)


def test_measure_without_printed_signatures_has_none() -> None:
    output = validated(sample_one_note_page())

    staff = converted_staff(output=output, page_number=1)

    measure = staff.measures[0]
    assert measure.printed_number is None
    assert measure.printed_time_signature is None
    assert measure.printed_key_signature is None
    assert measure.printed_clefs == ()


def test_measure_provenance_has_box_and_confidence_without_alternatives() -> None:
    output = validated(sample_one_note_page())

    staff = converted_staff(output=output, page_number=4)

    provenance = staff.measures[0].provenance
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

    staff = converted_staff(output=output, page_number=2)

    assert [measure.element_id for measure in staff.measures] == [
        "P1-pg2-m1",
        "P1-pg2-m2",
        "P1-pg2-m3",
        "P1-pg2-m4",
        "P1-pg2-m5",
    ]
    for rest_measure in staff.measures[1:4]:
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

    staff = converted_staff(output=output, page_number=1)

    first_measure, second_measure = staff.measures
    assert first_measure.printed_number == "33"
    assert first_measure.printed_time_signature == TimeSignature(beats=4, beat_unit=4)
    assert first_measure.printed_key_signature == KeySignature(fifths=-1)
    assert first_measure.printed_clefs == (StaffClef(staff_number=1, clef=Clef.TREBLE),)
    assert second_measure.printed_number is None
    assert second_measure.printed_time_signature is None
    assert second_measure.printed_key_signature is None
    assert second_measure.printed_clefs == ()
    assert second_measure.provenance == first_measure.provenance

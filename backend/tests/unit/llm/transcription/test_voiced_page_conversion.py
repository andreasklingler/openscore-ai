from dataclasses import replace

import pytest
from pydantic import JsonValue

from app.domain.assembly import PartIdentity
from app.domain.pages import PageMeasure
from app.domain.part_assignment import (
    AssignedVoice,
    PartAssignment,
    StaffAssignment,
    StaffPosition,
)
from app.domain.score.element_id import ElementId
from app.domain.score.events import Chord, Note, notes_and_rests_of_event
from app.domain.score.pitch import Step
from app.domain.validation import InvalidDomainValueError
from app.llm.transcription.voiced_output_schema import VoicedPageOutput
from app.llm.transcription.voiced_page_conversion import multi_staff_page_from_voiced_output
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


def one_part_assignment(*, page_number: int) -> PartAssignment:
    """The single staff of the sample output as part P1, voices keeping their numbers."""
    position = StaffPosition(page_number=page_number, system_number=1, staff_number=1)
    voices = tuple(
        AssignedVoice(
            part_id=ElementId("P1"), read_voice_number=number, voice_number_in_part=number
        )
        for number in (1, 2)
    )
    return PartAssignment(
        parts=(PartIdentity(element_id=ElementId("P1"), name="Part 1"),),
        staff_assignments=(StaffAssignment(position=position, voices=voices),),
    )


def converted_measures(*, measures: list[JsonObject]) -> tuple[PageMeasure, ...]:
    output = validated_voiced(sample_voiced_page_output(measures=measures))
    part_assignment = one_part_assignment(page_number=3)
    page = multi_staff_page_from_voiced_output(
        output=output, page_number=3, part_assignment=part_assignment
    )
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


def split_staff_assignment(*, skipped_staff_count: int = 0) -> PartAssignment:
    """Staff 1 split into P1 (voice 1) and P2 (voice 2); further staves are skipped."""
    parts = tuple(
        PartIdentity(element_id=ElementId(part_id), name=part_id) for part_id in ("P1", "P2")
    )
    voices = tuple(
        AssignedVoice(part_id=part.element_id, read_voice_number=number)
        for number, part in enumerate(parts, start=1)
    )
    position = StaffPosition(page_number=1, system_number=1, staff_number=1)
    skipped_positions = frozenset(
        StaffPosition(page_number=1, system_number=1, staff_number=number)
        for number in range(2, 2 + skipped_staff_count)
    )
    return PartAssignment(
        parts=parts,
        staff_assignments=(StaffAssignment(position=position, voices=voices),),
        skipped_positions=skipped_positions,
    )


def two_voice_staves_output(*, staff_count: int) -> VoicedPageOutput:
    staves = [
        sample_staff_output(
            system_number=1, staff_number=number, measures=[sample_two_voice_measure_output()]
        )
        for number in range(1, staff_count + 1)
    ]
    return validated_voiced(sample_multi_staff_page_output(staves=staves))


def test_the_voices_of_a_split_staff_get_ids_of_two_parts() -> None:
    page = multi_staff_page_from_voiced_output(
        output=two_voice_staves_output(staff_count=1),
        page_number=1,
        part_assignment=split_staff_assignment(),
    )

    (measure,) = page.systems[0].staves[0].measures
    assert measure.element_id == "P1-pg1-m1"
    event_ids = [
        element.element_id
        for voice in measure.voices
        for event in voice.events
        for element in notes_and_rests_of_event(event)
    ]
    assert event_ids == ["P1-pg1-m1-v1-e1", "P2-pg1-m1-v1-e1"]


def test_a_skipped_staff_stays_on_the_page_with_ids_of_no_part() -> None:
    page = multi_staff_page_from_voiced_output(
        output=two_voice_staves_output(staff_count=2),
        page_number=1,
        part_assignment=split_staff_assignment(skipped_staff_count=1),
    )

    (measure,) = page.systems[0].staves[1].measures
    assert measure.element_id == "skipped2-pg1-m1"


def test_a_staff_without_a_part_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError):
        multi_staff_page_from_voiced_output(
            output=two_voice_staves_output(staff_count=2),
            page_number=1,
            part_assignment=split_staff_assignment(),
        )


def staff_in_part(
    *, staff_number: int, part_id: str, voice_numbers: tuple[int, int]
) -> StaffAssignment:
    """A staff of system 1 whose read voices 1 and 2 go to one part."""
    voices = tuple(
        AssignedVoice(
            part_id=ElementId(part_id), read_voice_number=read_number, voice_number_in_part=number
        )
        for read_number, number in enumerate(voice_numbers, start=1)
    )
    position = StaffPosition(page_number=1, system_number=1, staff_number=staff_number)
    return StaffAssignment(position=position, voices=voices)


def test_a_voice_with_events_but_no_part_is_rejected() -> None:
    split = split_staff_assignment()
    (staff,) = split.staff_assignments
    first_voice_only = replace(staff, voices=staff.voices[:1])

    with pytest.raises(InvalidDomainValueError):
        multi_staff_page_from_voiced_output(
            output=two_voice_staves_output(staff_count=1),
            page_number=1,
            part_assignment=replace(split, staff_assignments=(first_voice_only,)),
        )


def test_both_staves_of_a_keyboard_part_share_measure_ids_but_not_voice_lines() -> None:
    assignment = PartAssignment(
        parts=(PartIdentity(element_id=ElementId("P1"), name="Piano"),),
        staff_assignments=(
            staff_in_part(staff_number=1, part_id="P1", voice_numbers=(1, 2)),
            staff_in_part(staff_number=2, part_id="P1", voice_numbers=(3, 4)),
        ),
    )

    page = multi_staff_page_from_voiced_output(
        output=two_voice_staves_output(staff_count=2), page_number=1, part_assignment=assignment
    )

    measures = [staff.measures[0] for staff in page.systems[0].staves]
    assert [measure.element_id for measure in measures] == ["P1-pg1-m1", "P1-pg1-m1"]
    lower_event = measures[1].voices[1].events[0]
    assert isinstance(lower_event, Note)
    assert lower_event.element_id == "P1-pg1-m1-v4-e1"


def test_a_padded_measure_names_the_part_of_its_staff() -> None:
    staves = [
        sample_staff_output(
            system_number=1,
            staff_number=1,
            measures=[sample_two_voice_measure_output(), sample_two_voice_measure_output()],
        ),
        sample_staff_output(
            system_number=1, staff_number=2, measures=[sample_two_voice_measure_output()]
        ),
    ]
    assignment = PartAssignment(
        parts=tuple(
            PartIdentity(element_id=ElementId(part_id), name=part_id) for part_id in ("P1", "P3")
        ),
        staff_assignments=(
            staff_in_part(staff_number=1, part_id="P1", voice_numbers=(1, 2)),
            staff_in_part(staff_number=2, part_id="P3", voice_numbers=(1, 2)),
        ),
    )

    page = multi_staff_page_from_voiced_output(
        output=validated_voiced(sample_multi_staff_page_output(staves=staves)),
        page_number=1,
        part_assignment=assignment,
    )

    assert page.systems[0].staves[1].measures[1].element_id == "P3-pg1-m2"

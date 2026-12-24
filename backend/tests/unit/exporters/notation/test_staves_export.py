"""Export of two voices on one staff and of parts over two or three staves."""

from collections import Counter
from dataclasses import replace
from fractions import Fraction
from xml.etree import ElementTree

from app.domain.comparison.score_comparison import (
    compare_scores,
    compared_score_from_score,
)
from app.domain.score.basics.duration import (
    Duration,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.basics.pitch import (
    Pitch,
)
from app.domain.score.basics.signatures import (
    Clef,
    KeySignature,
    StaffClef,
)
from app.domain.score.model.events import (
    Note,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from app.evaluation.answers.answer_key import (
    compared_score_from_answer_key,
)
from app.exporters.notation.music21_export import (
    midi_from_score,
    musicxml_from_score,
)
from app.exporters.sound.midi_settings import (
    MidiSettings,
)
from tests.unit.exporters.music21_reader import (
    ReadBackMeasure,
    read_back_midi,
    read_back_musicxml,
)
from tests.unit.exporters.score_builders import (
    C4,
    D4,
    E4,
    G4,
    HALF,
    WHOLE,
    measure_of,
    note_of,
    tied_note_of,
)

PIANO_AT_100 = MidiSettings(tempo_in_quarter_notes_per_minute=100, general_midi_program=0)


def _voice(*, voice_number: int, staff_number: int, notes: tuple[Note, ...]) -> Voice:
    return Voice(voice_number=voice_number, staff_number=staff_number, events=notes)


def _note(*, element_id: str, pitch: Pitch, duration: Duration = WHOLE) -> Note:
    return note_of(element_id=element_id, pitch=pitch, duration=duration)


def _measure(*, index: int, voices: tuple[Voice, ...]) -> Measure:
    return replace(measure_of(index=index, events=()), voices=voices)


def _piano_score() -> Score:
    """Two measures: two voices above and one below, then only the lower staff."""
    upper = _voice(
        voice_number=1,
        staff_number=1,
        notes=(_note(element_id="P1-pg1-m1-v1-e1", pitch=G4),),
    )
    middle = _voice(
        voice_number=2,
        staff_number=1,
        notes=(_note(element_id="P1-pg1-m1-v2-e1", pitch=E4),),
    )
    lower = _voice(
        voice_number=3,
        staff_number=2,
        notes=(_note(element_id="P1-pg1-m1-v3-e1", pitch=C4),),
    )
    first_measure = replace(
        _measure(index=0, voices=(upper, middle, lower)),
        printed_key_signature=KeySignature(fifths=1),
    )
    lower_alone = _voice(
        voice_number=3,
        staff_number=2,
        notes=(_note(element_id="P1-pg1-m2-v3-e1", pitch=D4),),
    )
    second_measure = replace(
        _measure(index=1, voices=(lower_alone,)),
        printed_clefs=(StaffClef(staff_number=2, clef=Clef.TREBLE),),
    )
    piano = Part(
        element_id=element_id_from_text("P1"),
        name="Piano",
        instrument=Instrument.PIANO,
        measures=(first_measure, second_measure),
    )
    return Score(parts=(piano,))


def _written_ids(musicxml: bytes) -> Counter[str]:
    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    return Counter(element.attrib["id"] for element in root.iter() if "id" in element.attrib)


def _pitch_names(measure: ReadBackMeasure) -> list[list[str]]:
    """The pitches of each voice that has any, without the hidden rests of empty staves."""
    pitch_names_per_voice = [
        [event.pitch_name for event in events if event.pitch_name is not None]
        for events in measure.events_by_voice.values()
    ]
    return [pitch_names for pitch_names in pitch_names_per_voice if pitch_names]


def _voice_and_staff_pairs(measure: ElementTree.Element) -> list[tuple[str, str]]:
    pairs = {
        (note.findtext("voice", default=""), note.findtext("staff", default=""))
        for note in measure.findall("note")
    }
    return sorted(pairs)


def test_part_with_two_staves_is_written_as_one_part_with_a_staff_per_note() -> None:
    musicxml = musicxml_from_score(_piano_score())

    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    assert len(root.findall("part")) == 1
    assert root.findtext("part/measure/attributes/staves") == "2"
    staff_by_note_id = {note.get("id"): note.findtext("staff") for note in root.iter("note")}
    assert staff_by_note_id["P1-pg1-m1-v1-e1"] == "1"
    assert staff_by_note_id["P1-pg1-m1-v2-e1"] == "1"
    assert staff_by_note_id["P1-pg1-m1-v3-e1"] == "2"
    assert staff_by_note_id["P1-pg1-m2-v3-e1"] == "2"


def test_each_staff_keeps_its_voices_clef_and_key() -> None:
    read_back = read_back_musicxml(musicxml_from_score(_piano_score()))

    upper_staff, lower_staff = read_back.parts
    assert [_pitch_names(measure) for measure in upper_staff.measures] == [[["G4"], ["E4"]], []]
    assert [_pitch_names(measure) for measure in lower_staff.measures] == [[["C4"]], [["D4"]]]
    assert [measure.clef_name for measure in upper_staff.measures] == ["TrebleClef", None]
    assert [measure.clef_name for measure in lower_staff.measures] == ["BassClef", "TrebleClef"]
    assert upper_staff.measures[0].key_fifths == lower_staff.measures[0].key_fifths == 1


def test_every_id_of_a_part_with_two_staves_is_written_once() -> None:
    written_ids = _written_ids(musicxml_from_score(_piano_score()))

    expected_ids = [
        "P1-pg1-m1",
        "P1-pg1-m2",
        "P1-pg1-m1-v1-e1",
        "P1-pg1-m1-v2-e1",
        "P1-pg1-m1-v3-e1",
        "P1-pg1-m2-v3-e1",
    ]
    assert {element_id: written_ids[element_id] for element_id in expected_ids} == dict.fromkeys(
        expected_ids, 1
    )


def test_voice_numbers_are_unique_within_a_measure_across_staves() -> None:
    musicxml = musicxml_from_score(_piano_score())

    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    first_measure, second_measure = root.findall("part/measure")
    assert _voice_and_staff_pairs(first_measure) == [("1", "1"), ("2", "1"), ("3", "2")]
    # The empty upper staff holds a hidden rest, so the lower voice is numbered after it.
    assert _voice_and_staff_pairs(second_measure) == [("1", "1"), ("2", "2")]


def test_organ_part_has_three_staves_and_a_following_part_keeps_one() -> None:
    manual = _voice(
        voice_number=1, staff_number=1, notes=(_note(element_id="P1-pg1-m1-v1-e1", pitch=G4),)
    )
    pedal = _voice(
        voice_number=2, staff_number=3, notes=(_note(element_id="P1-pg1-m1-v2-e1", pitch=C4),)
    )
    organ = Part(
        element_id=element_id_from_text("P1"),
        name="Organ",
        measures=(_measure(index=0, voices=(manual, pedal)),),
    )
    alto_note = _note(element_id="P2-pg1-m1-v1-e1", pitch=D4)
    alto_measure = replace(
        _measure(index=0, voices=(_voice(voice_number=1, staff_number=1, notes=(alto_note,)),)),
        element_id=element_id_from_text("P2-pg1-m1"),
    )
    alto = Part(element_id=element_id_from_text("P2"), name="Alto", measures=(alto_measure,))

    musicxml = musicxml_from_score(Score(parts=(organ, alto)))

    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    assert [name.text for name in root.iter("part-name")] == ["Organ", "Alto"]
    organ_element, alto_element = root.findall("part")
    assert organ_element.findtext("measure/attributes/staves") == "3"
    clef_signs = [clef.findtext("sign") for clef in organ_element.iter("clef")]
    assert clef_signs == ["G", "F", "F"]
    staff_by_note_id = {
        note.get("id"): note.findtext("staff") for note in organ_element.iter("note")
    }
    assert staff_by_note_id["P1-pg1-m1-v1-e1"] == "1"
    assert staff_by_note_id["P1-pg1-m1-v2-e1"] == "3"
    assert alto_element.find("measure/attributes/staves") is None


def _soprano_and_alto_measure(*, index: int, soprano_note: Note) -> Measure:
    """One measure of a shared staff: the soprano's whole note over two alto half notes."""
    element_id_start = f"P1-pg1-m{index + 1}-v2"
    alto_notes = (
        _note(element_id=f"{element_id_start}-e1", pitch=C4, duration=HALF),
        _note(element_id=f"{element_id_start}-e2", pitch=D4, duration=HALF),
    )
    voices = (
        _voice(voice_number=1, staff_number=1, notes=(soprano_note,)),
        _voice(voice_number=2, staff_number=1, notes=alto_notes),
    )
    return _measure(index=index, voices=voices)


def test_two_voices_on_one_staff_keep_their_ties_over_the_bar_line() -> None:
    tied_soprano_note = tied_note_of(element_id="P1-pg1-m1-v1-e1", pitch=G4, duration=WHOLE)
    last_soprano_note = _note(element_id="P1-pg1-m2-v1-e1", pitch=G4)
    measures = (
        _soprano_and_alto_measure(index=0, soprano_note=tied_soprano_note),
        _soprano_and_alto_measure(index=1, soprano_note=last_soprano_note),
    )
    part = Part(element_id=element_id_from_text("P1"), name="S/A", measures=measures)
    score = Score(parts=(part,))

    read_back = read_back_musicxml(musicxml_from_score(score))
    midi = read_back_midi(midi_from_score(score=score, settings=PIANO_AT_100))

    first_measure, second_measure = read_back.parts[0].measures
    assert [event.tie_type for event in first_measure.events_by_voice["1"]] == ["start"]
    assert [event.tie_type for event in second_measure.events_by_voice["1"]] == ["stop"]
    assert _pitch_names(second_measure) == [["G4"], ["C4", "D4"]]
    assert midi.track_names == ("S/A, voice 1", "S/A, voice 2")
    soprano_track, alto_track = midi.notes_per_track
    assert [(note.pitch_name, note.quarter_length) for note in soprano_track] == [
        ("G4", Fraction(8))
    ]
    assert [note.pitch_name for note in alto_track] == ["C4", "D4", "C4", "D4"]


def test_midi_of_a_part_with_two_staves_has_a_track_per_voice_line() -> None:
    midi = read_back_midi(midi_from_score(score=_piano_score(), settings=PIANO_AT_100))

    assert midi.track_names == ("Piano, voice 1", "Piano, voice 2", "Piano, voice 3")
    lower_track = midi.notes_per_track[2]
    assert [(note.pitch_name, note.start) for note in lower_track] == [
        ("C4", Fraction(0)),
        ("D4", Fraction(4)),
    ]


def test_answer_key_reader_reads_an_exported_keyboard_part_back() -> None:
    score = _piano_score()
    answer_key = compared_score_from_answer_key(musicxml_from_score(score))

    comparison = compare_scores(transcribed=compared_score_from_score(score), answer_key=answer_key)

    assert [part.name for part in answer_key.parts] == ["Piano"]
    assert answer_key.parts[0].staff_count == 2
    assert comparison.event_counts().answer_key_event_count == 4
    assert comparison.event_counts().edit_distance == 0

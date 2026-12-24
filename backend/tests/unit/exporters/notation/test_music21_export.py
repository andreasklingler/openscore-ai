from collections import Counter
from dataclasses import replace
from fractions import Fraction
from xml.etree import ElementTree

import pytest

from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.signatures import (
    Clef,
    KeySignature,
    StaffClef,
    TimeSignature,
)
from app.domain.score.model.measure import (
    Voice,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from app.exporters.notation.music21_export import (
    midi_from_score,
    musicxml_from_score,
)
from app.exporters.notation.title_credits import (
    COMPOSER_PLACEMENT,
)
from app.exporters.sound.midi_settings import (
    MidiSettings,
)
from tests.unit.exporters.music21_reader import (
    ReadBackEvent,
    ReadBackMidiNote,
    read_back_midi,
    read_back_musicxml,
)
from tests.unit.exporters.score_builders import (
    B_FLAT_4,
    C4,
    D4,
    DOTTED_QUARTER,
    E4,
    EIGHTH,
    F4,
    F_SHARP_4,
    G4,
    HALF,
    WHOLE,
    full_measure_rest_of,
    measure_of,
    note_of,
    rest_of,
    score_of,
    tied_note_of,
)

PIANO_AT_100 = MidiSettings(tempo_in_quarter_notes_per_minute=100, general_midi_program=0)


def melody_score() -> Score:
    """Three measures: notes and rests, a tie over the bar line, a full-measure rest in 3/4."""
    first_measure = measure_of(
        index=0,
        events=(
            note_of(element_id="P1-pg1-m1-v1-e1", pitch=C4, duration=DOTTED_QUARTER),
            note_of(element_id="P1-pg1-m1-v1-e2", pitch=D4, duration=EIGHTH),
            rest_of(element_id="P1-pg1-m1-v1-e3"),
            tied_note_of(element_id="P1-pg1-m1-v1-e4", pitch=B_FLAT_4),
        ),
    )
    second_measure = measure_of(
        index=1,
        events=(
            note_of(element_id="P1-pg1-m2-v1-e1", pitch=B_FLAT_4, duration=HALF),
            note_of(element_id="P1-pg1-m2-v1-e2", pitch=E4, duration=HALF),
        ),
    )
    third_measure = replace(
        measure_of(index=2, events=(full_measure_rest_of("P1-pg2-m1-v1-e1"),)),
        element_id=element_id_from_text("P1-pg2-m1"),
        printed_time_signature=TimeSignature(beats=3, beat_unit=4),
    )
    return score_of((first_measure, second_measure, third_measure))


def written_ids(musicxml: bytes) -> Counter[str]:
    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    ids: Counter[str] = Counter()
    for element_name in ("measure", "note"):
        for element in root.iter(element_name):
            element_id = element.get("id")
            if element_id is not None:
                ids[element_id] += 1
    return ids


def test_pitches_durations_and_rests_survive_the_round_trip() -> None:
    musicxml = musicxml_from_score(melody_score())

    read_back = read_back_musicxml(musicxml)

    first_measure_events = read_back.parts[0].measures[0].events_by_voice["1"]
    assert [event.pitch_name for event in first_measure_events] == ["C4", "D4", None, "B-4"]
    assert [event.quarter_length for event in first_measure_events] == [
        Fraction(3, 2),
        Fraction(1, 2),
        Fraction(1),
        Fraction(1),
    ]


def test_tie_over_the_bar_line_starts_and_stops() -> None:
    musicxml = musicxml_from_score(melody_score())

    measures = read_back_musicxml(musicxml).parts[0].measures

    tied_from = measures[0].events_by_voice["1"][3]
    tied_to = measures[1].events_by_voice["1"][0]
    assert (tied_from.tie_type, tied_to.tie_type) == ("start", "stop")


def test_full_measure_rest_fills_the_measure_and_is_marked_as_whole_bar() -> None:
    musicxml = musicxml_from_score(melody_score())

    third_measure = read_back_musicxml(musicxml).parts[0].measures[2]

    assert third_measure.events_by_voice["1"] == (
        ReadBackEvent(
            pitch_name=None, quarter_length=Fraction(3), tie_type=None, is_full_measure_rest=True
        ),
    )
    assert b'<rest measure="yes"' in musicxml


def test_first_measure_gets_default_signatures_when_none_is_printed() -> None:
    musicxml = musicxml_from_score(melody_score())

    first_measure = read_back_musicxml(musicxml).parts[0].measures[0]

    assert first_measure.clef_name == "TrebleClef"
    assert first_measure.key_fifths == 0
    assert first_measure.time_signature == "4/4"


def test_signatures_are_written_where_printed_and_not_repeated() -> None:
    score = melody_score()
    first_measure = replace(
        score.parts[0].measures[0],
        printed_key_signature=KeySignature(fifths=-1),
        printed_clefs=(StaffClef(staff_number=1, clef=Clef.TREBLE_OCTAVE_DOWN),),
    )
    second_measure = replace(
        score.parts[0].measures[1], printed_clefs=(StaffClef(staff_number=1, clef=Clef.BASS),)
    )
    measures = (first_measure, second_measure, score.parts[0].measures[2])

    musicxml = musicxml_from_score(score_of(measures))

    read_back_measures = read_back_musicxml(musicxml).parts[0].measures
    assert [measure.clef_name for measure in read_back_measures] == [
        "Treble8vbClef",
        "BassClef",
        None,
    ]
    assert [measure.key_fifths for measure in read_back_measures] == [-1, None, None]
    assert [measure.time_signature for measure in read_back_measures] == ["4/4", None, "3/4"]


def test_signatures_printed_again_at_a_new_system_are_not_written_again() -> None:
    score = melody_score()
    treble_clef = (StaffClef(staff_number=1, clef=Clef.TREBLE),)
    f_major = KeySignature(fifths=-1)
    first_measure = replace(
        score.parts[0].measures[0], printed_key_signature=f_major, printed_clefs=treble_clef
    )
    second_measure_starting_a_system = replace(
        score.parts[0].measures[1], printed_key_signature=f_major, printed_clefs=treble_clef
    )
    measures = (first_measure, second_measure_starting_a_system, score.parts[0].measures[2])

    musicxml = musicxml_from_score(score_of(measures))

    read_back_measures = read_back_musicxml(musicxml).parts[0].measures
    assert [measure.clef_name for measure in read_back_measures] == ["TrebleClef", None, None]
    assert [measure.key_fifths for measure in read_back_measures] == [-1, None, None]


def test_key_change_at_a_new_system_is_written() -> None:
    score = melody_score()
    first_measure = replace(
        score.parts[0].measures[0], printed_key_signature=KeySignature(fifths=-1)
    )
    second_measure_in_g_major = replace(
        score.parts[0].measures[1], printed_key_signature=KeySignature(fifths=1)
    )
    measures = (first_measure, second_measure_in_g_major, score.parts[0].measures[2])

    musicxml = musicxml_from_score(score_of(measures))

    read_back_measures = read_back_musicxml(musicxml).parts[0].measures
    assert [measure.key_fifths for measure in read_back_measures] == [-1, 1, None]


@pytest.mark.parametrize(
    ("clef", "music21_clef_name"),
    [
        (Clef.TREBLE, "TrebleClef"),
        (Clef.BASS, "BassClef"),
        (Clef.ALTO, "AltoClef"),
        (Clef.TENOR, "TenorClef"),
        (Clef.TREBLE_OCTAVE_DOWN, "Treble8vbClef"),
    ],
)
def test_every_clef_is_written(clef: Clef, music21_clef_name: str) -> None:
    score = melody_score()
    first_measure = replace(
        score.parts[0].measures[0], printed_clefs=(StaffClef(staff_number=1, clef=clef),)
    )
    measures = (first_measure, *score.parts[0].measures[1:])

    read_back = read_back_musicxml(musicxml_from_score(score_of(measures)))

    assert read_back.parts[0].measures[0].clef_name == music21_clef_name


def test_accidentals_are_shown_as_the_key_requires() -> None:
    g_major_measure = replace(
        measure_of(
            index=0,
            events=(
                note_of(element_id="P1-pg1-m1-v1-e1", pitch=F_SHARP_4),
                note_of(element_id="P1-pg1-m1-v1-e2", pitch=F4),
                note_of(element_id="P1-pg1-m1-v1-e3", pitch=G4, duration=HALF),
            ),
        ),
        printed_key_signature=KeySignature(fifths=1),
    )

    musicxml = musicxml_from_score(score_of((g_major_measure,)))

    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    accidentals = [element.text for element in root.iter("accidental")]
    assert accidentals == ["natural"]
    pitch_names = [
        event.pitch_name
        for event in read_back_musicxml(musicxml).parts[0].measures[0].events_by_voice["1"]
    ]
    assert pitch_names == ["F#4", "F4", "G4"]


def test_several_voices_in_a_measure_keep_their_events() -> None:
    upper_voice = Voice(voice_number=1, events=(note_of(element_id="P1-pg1-m1-v1-e1", pitch=G4),))
    lower_voice = Voice(voice_number=2, events=(note_of(element_id="P1-pg1-m1-v2-e1", pitch=C4),))
    measure = replace(measure_of(index=0, events=()), voices=(upper_voice, lower_voice))

    musicxml = musicxml_from_score(score_of((measure,)))

    events_by_voice = read_back_musicxml(musicxml).parts[0].measures[0].events_by_voice
    assert events_by_voice["1"][0].pitch_name == "G4"
    assert events_by_voice["2"][0].pitch_name == "C4"


def test_every_measure_note_and_rest_id_is_written_once() -> None:
    score = melody_score()

    musicxml = musicxml_from_score(score)

    ids = written_ids(musicxml)
    expected_ids = {
        "P1-pg1-m1",
        "P1-pg1-m1-v1-e1",
        "P1-pg1-m1-v1-e2",
        "P1-pg1-m1-v1-e3",
        "P1-pg1-m1-v1-e4",
        "P1-pg1-m2",
        "P1-pg1-m2-v1-e1",
        "P1-pg1-m2-v1-e2",
        "P1-pg2-m1",
        "P1-pg2-m1-v1-e1",
    }
    assert {element_id: ids[element_id] for element_id in expected_ids} == dict.fromkeys(
        expected_ids, 1
    )


def test_title_composer_and_part_name_are_written() -> None:
    score = replace(melody_score(), title="Evening Song", composer="Anonymous")

    read_back = read_back_musicxml(musicxml_from_score(score))

    assert read_back.title == "Evening Song"
    assert read_back.composer == "Anonymous"
    assert read_back.parts[0].name == "Soprano"


def test_unknown_title_is_written_empty_instead_of_a_music21_default() -> None:
    musicxml = musicxml_from_score(melody_score())

    assert b"Music21" not in musicxml
    assert read_back_musicxml(musicxml).composer == ""


def test_several_parts_are_written_in_order() -> None:
    soprano = melody_score().parts[0]
    alto_measures = tuple(
        replace(
            measure_of(
                index=index,
                events=(note_of(element_id=f"P2-pg1-m{index + 1}-v1-e1", pitch=C4),),
            ),
            element_id=element_id_from_text(f"P2-pg1-m{index + 1}"),
        )
        for index in range(3)
    )
    alto = Part(element_id=element_id_from_text("P2"), name="Alto", measures=alto_measures)

    read_back = read_back_musicxml(musicxml_from_score(Score(parts=(soprano, alto))))

    assert [part.name for part in read_back.parts] == ["Soprano", "Alto"]


def test_midi_has_the_notes_with_ties_joined() -> None:
    midi = midi_from_score(score=melody_score(), settings=PIANO_AT_100)

    read_back = read_back_midi(midi)

    assert read_back.notes_per_track == (
        (
            ReadBackMidiNote(pitch_name="C4", start=Fraction(0), quarter_length=Fraction(3, 2)),
            ReadBackMidiNote(pitch_name="D4", start=Fraction(3, 2), quarter_length=Fraction(1, 2)),
            ReadBackMidiNote(pitch_name="B-4", start=Fraction(3), quarter_length=Fraction(3)),
            ReadBackMidiNote(pitch_name="E4", start=Fraction(6), quarter_length=Fraction(2)),
        ),
    )


def test_midi_uses_tempo_and_sound_from_the_settings() -> None:
    violin_at_72 = MidiSettings(tempo_in_quarter_notes_per_minute=72, general_midi_program=40)

    read_back = read_back_midi(midi_from_score(score=melody_score(), settings=violin_at_72))

    assert read_back.tempos == (72.0,)
    assert set(read_back.midi_programs) == {40}


def test_tie_chain_round_trips_with_continue_in_the_middle() -> None:
    events = (
        tied_note_of(element_id="P1-pg1-m1-v1-e1", pitch=G4),
        tied_note_of(element_id="P1-pg1-m1-v1-e2", pitch=G4),
        note_of(element_id="P1-pg1-m1-v1-e3", pitch=G4, duration=HALF),
    )

    musicxml = musicxml_from_score(score_of((measure_of(index=0, events=events),)))

    read_back_events = read_back_musicxml(musicxml).parts[0].measures[0].events_by_voice["1"]
    assert [event.tie_type for event in read_back_events] == ["start", "continue", "stop"]


def test_midi_has_one_track_per_voice_line_of_every_part() -> None:
    upper_voice = Voice(
        voice_number=1, events=(note_of(element_id="P1-pg1-m1-v1-e1", pitch=G4, duration=WHOLE),)
    )
    lower_voice = Voice(
        voice_number=2, events=(note_of(element_id="P1-pg1-m1-v2-e1", pitch=E4, duration=WHOLE),)
    )
    two_voice_measure = replace(measure_of(index=0, events=()), voices=(upper_voice, lower_voice))
    soprano = score_of((two_voice_measure,)).parts[0]
    bass_measure = replace(
        measure_of(
            index=0, events=(note_of(element_id="P2-pg1-m1-v1-e1", pitch=C4, duration=WHOLE),)
        ),
        element_id=element_id_from_text("P2-pg1-m1"),
    )
    bass = Part(element_id=element_id_from_text("P2"), name="Bass", measures=(bass_measure,))

    read_back = read_back_midi(
        midi_from_score(score=Score(parts=(soprano, bass)), settings=PIANO_AT_100)
    )

    first_pitch_per_track = [notes[0].pitch_name for notes in read_back.notes_per_track]
    assert first_pitch_per_track == ["G4", "E4", "C4"]


def soprano_and_alto_score() -> Score:
    """Two parts with one measure each: a G4 for the soprano, a C4 for the alto."""
    soprano_measure = measure_of(
        index=0, events=(note_of(element_id="P1-pg1-m1-v1-e1", pitch=G4, duration=WHOLE),)
    )
    alto_measure = replace(
        measure_of(
            index=0, events=(note_of(element_id="P2-pg1-m1-v1-e1", pitch=C4, duration=WHOLE),)
        ),
        element_id=element_id_from_text("P2-pg1-m1"),
    )
    soprano = score_of((soprano_measure,)).parts[0]
    alto = Part(element_id=element_id_from_text("P2"), name="Alto", measures=(alto_measure,))
    return Score(parts=(soprano, alto))


def test_every_part_keeps_its_own_notes_and_ids() -> None:
    musicxml = musicxml_from_score(soprano_and_alto_score())

    read_back_parts = read_back_musicxml(musicxml).parts
    first_pitch_per_part = [
        part.measures[0].events_by_voice["1"][0].pitch_name for part in read_back_parts
    ]
    assert first_pitch_per_part == ["G4", "C4"]
    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    note_ids_per_part = [
        [note.get("id") for note in part.iter("note")] for part in root.findall("part")
    ]
    assert note_ids_per_part == [["P1-pg1-m1-v1-e1"], ["P2-pg1-m1-v1-e1"]]


def test_midi_tracks_are_named_after_their_parts() -> None:
    midi = midi_from_score(score=soprano_and_alto_score(), settings=PIANO_AT_100)

    read_back = read_back_midi(midi)

    assert read_back.track_names == ("Soprano", "Alto")


def test_midi_tracks_play_on_their_own_channels() -> None:
    midi = midi_from_score(score=soprano_and_alto_score(), settings=PIANO_AT_100)

    read_back = read_back_midi(midi)

    assert read_back.channels_per_track == (frozenset({1}), frozenset({2}))


def test_title_composer_and_date_are_written_as_credits() -> None:
    score = replace(
        melody_score(), title="Evening Song", composer="Anonymous", date_text="Ostern 1891"
    )

    read_back = read_back_musicxml(musicxml_from_score(score))

    assert read_back.credit_texts == ("Evening Song", "Anonymous", "Ostern 1891")


@pytest.mark.parametrize("date_text", ["1891", "~1891", "Ostern 1891"])
def test_date_is_written_into_the_identification_as_on_the_sheet(date_text: str) -> None:
    musicxml = musicxml_from_score(replace(melody_score(), date_text=date_text))

    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    date_field = root.find("identification/miscellaneous/miscellaneous-field[@name='date-text']")
    assert date_field is not None
    assert date_field.text == date_text


def test_credit_is_written_at_its_place_on_the_first_page() -> None:
    musicxml = musicxml_from_score(replace(melody_score(), composer="Anonymous"))

    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    credit = root.find("credit")
    assert credit is not None
    assert credit.get("page") == "1"
    credit_words = credit.find("credit-words")
    assert credit_words is not None
    assert credit_words.get("default-x") == str(COMPOSER_PLACEMENT.x_in_tenths)
    assert credit_words.get("default-y") == str(COMPOSER_PLACEMENT.y_in_tenths)
    assert credit_words.get("halign") == COMPOSER_PLACEMENT.alignment.value


@pytest.mark.parametrize("date_text", [None, ""])
def test_score_without_title_composer_and_date_has_no_credits(date_text: str | None) -> None:
    musicxml = musicxml_from_score(replace(melody_score(), date_text=date_text))

    assert b"<credit" not in musicxml
    assert b"<miscellaneous" not in musicxml


def test_a_note_across_the_bar_line_of_an_overfull_bar_stays_in_its_bar() -> None:
    # Five beats in 4/4: the last half note starts on the fourth beat.
    overfull_measure = measure_of(
        index=0,
        events=(
            note_of(element_id="P1-pg1-m1-v1-e1", pitch=C4, duration=HALF),
            note_of(element_id="P1-pg1-m1-v1-e2", pitch=D4),
            note_of(element_id="P1-pg1-m1-v1-e3", pitch=E4, duration=HALF),
        ),
    )
    next_measure = measure_of(
        index=1, events=(note_of(element_id="P1-pg1-m2-v1-e1", pitch=F4, duration=WHOLE),)
    )

    musicxml = musicxml_from_score(score_of((overfull_measure, next_measure)))

    first_bar, second_bar = ElementTree.fromstring(musicxml).iter("measure")  # noqa: S314 - ours
    assert [note.get("id") for note in first_bar.iter("note")] == [
        "P1-pg1-m1-v1-e1",
        "P1-pg1-m1-v1-e2",
        "P1-pg1-m1-v1-e3",
    ]
    assert [note.get("id") for note in second_bar.iter("note")] == ["P1-pg1-m2-v1-e1"]

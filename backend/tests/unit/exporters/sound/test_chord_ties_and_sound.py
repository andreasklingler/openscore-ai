"""Ties and sounding notes of chord notes."""

from fractions import Fraction

from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.model.events import (
    Event,
)
from app.domain.score.model.score import (
    Part,
)
from app.exporters.notation.music21_export import (
    midi_from_score,
    musicxml_from_score,
)
from app.exporters.sound.midi_settings import (
    MidiSettings,
)
from app.exporters.sound.sounding_notes import (
    sounding_voice_lines,
)
from app.exporters.sound.tie_marks import (
    TieMark,
    tie_marks_of_part,
)
from tests.unit.chord_builders import E4, G4, chord, note
from tests.unit.domain.review.rule_checks.score_builders import (
    measure_with_events,
    quarter_rest,
    score_of,
)
from tests.unit.exporters.music21_reader import read_back_midi

PIANO_AT_100 = MidiSettings(tempo_in_quarter_notes_per_minute=100, general_midi_program=0)
QUARTER_LENGTH = Fraction(1, 4)
HALF_LENGTH = Fraction(1, 2)


def part_with(*events: Event) -> Part:
    return score_of(measure_with_events(index=0, events=events)).parts[0]


def pitches_and_lengths(part: Part) -> list[tuple[object, Fraction]]:
    notes = sounding_voice_lines(part)[0].notes
    return [(sounding.pitch, sounding.length) for sounding in notes]


def marks_by_short_id(part: Part) -> dict[str, TieMark]:
    return {
        element_id.removeprefix("P1-pg1-m1-v1-"): mark
        for element_id, mark in tie_marks_of_part(part).items()
    }


def test_tied_chord_note_is_marked_and_sounds_on() -> None:
    first = chord(event_number=1, pitches=(E4, G4), tied=(True, False))
    second = chord(event_number=2, pitches=(E4, G4), tied=(False, False))
    score = score_of(measure_with_events(index=0, events=(first, second)))

    part = score.parts[0]

    assert marks_by_short_id(part) == {"e1-n1": TieMark.START, "e2-n1": TieMark.STOP}
    assert pitches_and_lengths(part) == [
        (E4, HALF_LENGTH),
        (G4, QUARTER_LENGTH),
        (G4, QUARTER_LENGTH),
    ]
    assert musicxml_from_score(score).count(b'<tie type="') == 2
    read_back = read_back_midi(midi_from_score(score=score, settings=PIANO_AT_100))
    midi_pitches = [midi_note.pitch_name for midi_note in read_back.notes_per_track[0]]
    assert sorted(midi_pitches) == ["E4", "G4", "G4"]


def test_two_tied_notes_of_one_pitch_each_take_their_own_target() -> None:
    part = part_with(
        chord(event_number=1, pitches=(E4, E4), tied=(True, True)),
        chord(event_number=2, pitches=(E4, E4), tied=(False, False)),
    )

    assert marks_by_short_id(part) == {
        "e1-n1": TieMark.START,
        "e1-n2": TieMark.START,
        "e2-n1": TieMark.STOP,
        "e2-n2": TieMark.STOP,
    }
    assert pitches_and_lengths(part) == [(E4, HALF_LENGTH), (E4, HALF_LENGTH)]


def test_second_tie_into_one_note_is_left_out() -> None:
    part = part_with(
        chord(event_number=1, pitches=(E4, E4), tied=(True, True)),
        note(element_id="P1-pg1-m1-v1-e2", pitch=E4),
    )

    assert marks_by_short_id(part) == {"e1-n1": TieMark.START, "e2": TieMark.STOP}


def test_tie_chain_runs_from_a_note_through_a_chord_to_a_note() -> None:
    part = part_with(
        note(element_id="P1-pg1-m1-v1-e1", pitch=E4, tied_to_next=True),
        chord(event_number=2, pitches=(E4, G4), tied=(True, False)),
        note(element_id="P1-pg1-m1-v1-e3", pitch=E4),
    )

    assert marks_by_short_id(part) == {
        "e1": TieMark.START,
        "e2-n1": TieMark.CONTINUE,
        "e3": TieMark.STOP,
    }
    assert pitches_and_lengths(part) == [(E4, Fraction(3, 4)), (G4, QUARTER_LENGTH)]
    assert ElementId("P1-pg1-m1-v1-e2-n2") not in tie_marks_of_part(part)


def test_tie_out_of_an_overfull_measure_exports_as_one_note() -> None:
    rests = tuple(quarter_rest(f"P1-pg1-m1-v1-e{number}") for number in range(1, 6))
    tied = note(element_id="P1-pg1-m1-v1-e6", pitch=E4, tied_to_next=True)
    overfull_measure = measure_with_events(index=0, events=(*rests, tied))
    target = note(element_id="P1-pg1-m2-v1-e1", pitch=E4)
    next_measure = measure_with_events(index=1, events=(target,))
    part = score_of(overfull_measure, next_measure).parts[0]

    notes = sounding_voice_lines(part)[0].notes

    assert [sounding.pitch for sounding in notes] == [E4]

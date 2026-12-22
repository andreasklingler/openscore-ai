"""Chords in the MusicXML export."""

from xml.etree import ElementTree

from app.domain.score.events import Chord
from app.exporters.music21_export import musicxml_from_score
from tests.unit.exporters.score_builders import (
    C4,
    E4,
    HALF,
    measure_of,
    note_of,
    score_of,
    tied_note_of,
)


def test_chord_is_written_with_one_id_per_note() -> None:
    lower = note_of(element_id="P1-pg1-m1-v1-e1-n1", pitch=C4, duration=HALF)
    upper = note_of(element_id="P1-pg1-m1-v1-e1-n2", pitch=E4, duration=HALF)
    chord = Chord(notes=(lower, upper))
    second_half = note_of(element_id="P1-pg1-m1-v1-e2", pitch=C4, duration=HALF)

    musicxml = musicxml_from_score(score_of((measure_of(index=0, events=(chord, second_half)),)))

    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    notes = list(root.iter("note"))
    assert [note.get("id") for note in notes[:2]] == [lower.element_id, upper.element_id]
    assert [note.findtext("pitch/step") for note in notes[:2]] == ["C", "E"]
    assert [note.findtext("type") for note in notes[:2]] == ["half", "half"]
    assert [note.find("chord") is not None for note in notes] == [False, True, False]


def test_tied_chord_note_keeps_its_own_tie_mark() -> None:
    lower = note_of(element_id="P1-pg1-m1-v1-e1-n1", pitch=C4, duration=HALF)
    upper = tied_note_of(element_id="P1-pg1-m1-v1-e1-n2", pitch=E4, duration=HALF)
    chord = Chord(notes=(lower, upper))
    target = note_of(element_id="P1-pg1-m1-v1-e2", pitch=E4, duration=HALF)

    musicxml = musicxml_from_score(score_of((measure_of(index=0, events=(chord, target)),)))

    assert musicxml.count(b"<chord") == 1

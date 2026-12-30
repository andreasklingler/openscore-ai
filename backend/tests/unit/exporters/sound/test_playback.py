from dataclasses import replace
from fractions import Fraction

from app.domain.score.marks.repeats import RepeatMarks
from app.exporters.sound.playback import playback_of_score
from tests.unit.exporters.score_builders import C4, G4, measure_of, note_of, score_of, tied_note_of

MIDDLE_C = 60


def test_a_repeated_bar_is_played_and_listed_twice() -> None:
    measure = replace(
        measure_of(index=0, events=(note_of(element_id="P1-pg1-m1-v1-e1", pitch=C4),)),
        repeat_marks=RepeatMarks(ends_repeat=True),
    )

    playback = playback_of_score(score_of((measure,)), quarter_notes_per_minute=90)

    assert [bar.start for bar in playback.bars] == [Fraction(0), Fraction(1)]
    assert [note.start for note in playback.lines[0].notes] == [Fraction(0), Fraction(1)]
    assert playback.lines[0].notes[0].midi_pitch == MIDDLE_C


def test_a_tied_note_names_every_written_note_it_sounds_for() -> None:
    measure = measure_of(
        index=0,
        events=(
            note_of(element_id="P1-pg1-m1-v1-e1", pitch=G4),
            tied_note_of(element_id="P1-pg1-m1-v1-e2", pitch=G4),
        ),
    )
    tied_start = replace(
        measure.voices[0],
        events=(
            tied_note_of(element_id="P1-pg1-m1-v1-e1", pitch=G4),
            note_of(element_id="P1-pg1-m1-v1-e2", pitch=G4),
        ),
    )

    playback = playback_of_score(
        score_of((replace(measure, voices=(tied_start,)),)), quarter_notes_per_minute=90
    )

    (only_note,) = playback.lines[0].notes
    assert only_note.element_ids == ("P1-pg1-m1-v1-e1", "P1-pg1-m1-v1-e2")
    assert only_note.length == Fraction(1, 2)

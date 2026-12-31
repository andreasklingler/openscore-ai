from dataclasses import replace
from fractions import Fraction

from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.signatures import TimeSignature
from app.domain.score.marks.repeats import RepeatMarks
from app.domain.score.model.score import Score
from app.exporters.sound.playback import playback_of_score
from tests.unit.exporters.score_builders import C4, G4, measure_of, note_of, score_of, tied_note_of

MIDDLE_C = 60


def test_a_repeated_bar_is_played_and_listed_twice() -> None:
    measure = replace(
        measure_of(index=0, events=(note_of(element_id="P1-pg1-m1-v1-e1", pitch=C4),)),
        repeat_marks=RepeatMarks(ends_repeat=True),
    )

    playback = playback_of_score(score_of((measure,)), quarter_notes_per_minute=90)

    assert [measure.start for measure in playback.measures] == [Fraction(0), Fraction(1)]
    assert [note.start for note in playback.lines[0].notes] == [Fraction(0), Fraction(1)]
    assert playback.lines[0].notes[0].midi_pitch == MIDDLE_C


def test_a_tied_note_names_every_written_note_it_sounds_for() -> None:
    measure = measure_of(
        index=0,
        events=(
            tied_note_of(element_id="P1-pg1-m1-v1-e1", pitch=G4),
            note_of(element_id="P1-pg1-m1-v1-e2", pitch=G4),
        ),
    )

    playback = playback_of_score(score_of((measure,)), quarter_notes_per_minute=90)

    (only_note,) = playback.lines[0].notes
    assert only_note.element_ids == ("P1-pg1-m1-v1-e1", "P1-pg1-m1-v1-e2")
    assert only_note.length == Fraction(1, 2)


def test_parts_stay_together_when_one_missed_a_time_signature() -> None:
    three_four = TimeSignature(beats=3, beat_unit=4)
    read_first = replace(measure_of(index=0, events=()), printed_time_signature=three_four)
    with_signature = score_of((read_first, measure_of(index=1, events=()))).parts[0]
    later_note = note_of(element_id="P2-pg1-m2-v1-e1", pitch=C4)
    without_signature = replace(
        with_signature,
        element_id=element_id_from_text("P2"),
        measures=(
            replace(measure_of(index=0, events=()), element_id=element_id_from_text("P2-m1")),
            replace(
                measure_of(index=1, events=(later_note,)), element_id=element_id_from_text("P2-m2")
            ),
        ),
    )
    score = Score(parts=(with_signature, without_signature))

    playback = playback_of_score(score, quarter_notes_per_minute=90)

    # The second part counts its first measure as 4/4; both parts wait for the longer one.
    assert playback.measures[1].start == Fraction(1)
    assert playback.lines[-1].notes[0].start == Fraction(1)


def test_every_measure_names_the_notes_and_rests_written_in_it() -> None:
    first = measure_of(index=0, events=(tied_note_of(element_id="P1-pg1-m1-v1-e1", pitch=G4),))
    second = measure_of(index=1, events=(note_of(element_id="P1-pg1-m2-v1-e1", pitch=G4),))

    playback = playback_of_score(score_of((first, second)), quarter_notes_per_minute=90)

    assert playback.measure_element_ids == (("P1-pg1-m1-v1-e1",), ("P1-pg1-m2-v1-e1",))

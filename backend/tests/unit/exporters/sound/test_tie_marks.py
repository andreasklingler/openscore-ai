from dataclasses import replace

from app.domain.score.model.measure import (
    Voice,
)
from app.exporters.sound.tie_marks import (
    TieMark,
    tie_marks_of_part,
)
from tests.unit.exporters.score_builders import (
    C4,
    G4,
    measure_of,
    note_of,
    rest_of,
    score_of,
    tied_note_of,
)


def test_tie_across_bar_line_starts_and_stops() -> None:
    first_measure = measure_of(
        index=0, events=(tied_note_of(element_id="P1-pg1-m1-v1-e1", pitch=G4),)
    )
    second_measure = measure_of(index=1, events=(note_of(element_id="P1-pg1-m2-v1-e1", pitch=G4),))
    score = score_of((first_measure, second_measure))

    tie_marks = tie_marks_of_part(score.parts[0])

    assert tie_marks == {"P1-pg1-m1-v1-e1": TieMark.START, "P1-pg1-m2-v1-e1": TieMark.STOP}


def test_note_in_the_middle_of_a_tie_chain_continues() -> None:
    events = (
        tied_note_of(element_id="P1-pg1-m1-v1-e1", pitch=G4),
        tied_note_of(element_id="P1-pg1-m1-v1-e2", pitch=G4),
        note_of(element_id="P1-pg1-m1-v1-e3", pitch=G4),
    )
    score = score_of((measure_of(index=0, events=events),))

    tie_marks = tie_marks_of_part(score.parts[0])

    assert tie_marks == {
        "P1-pg1-m1-v1-e1": TieMark.START,
        "P1-pg1-m1-v1-e2": TieMark.CONTINUE,
        "P1-pg1-m1-v1-e3": TieMark.STOP,
    }


def test_tie_into_a_rest_another_pitch_or_nothing_is_left_out() -> None:
    events = (
        tied_note_of(element_id="P1-pg1-m1-v1-e1", pitch=G4),
        rest_of(element_id="P1-pg1-m1-v1-e2"),
        tied_note_of(element_id="P1-pg1-m1-v1-e3", pitch=G4),
        tied_note_of(element_id="P1-pg1-m1-v1-e4", pitch=C4),
    )
    score = score_of((measure_of(index=0, events=events),))

    tie_marks = tie_marks_of_part(score.parts[0])

    assert tie_marks == {}


def test_ties_follow_each_voice_line_separately() -> None:
    upper_voice = Voice(
        voice_number=1, events=(tied_note_of(element_id="P1-pg1-m1-v1-e1", pitch=G4),)
    )
    lower_voice = Voice(voice_number=2, events=(note_of(element_id="P1-pg1-m1-v2-e1", pitch=G4),))
    measure = replace(measure_of(index=0, events=()), voices=(upper_voice, lower_voice))
    score = score_of((measure,))

    tie_marks = tie_marks_of_part(score.parts[0])

    assert tie_marks == {}

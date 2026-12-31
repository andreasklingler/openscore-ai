"""Rest bars combined into one on a voice sheet."""

from dataclasses import replace

from app.domain.score.basics.signatures import Clef, StaffClef
from app.domain.score.derived.long_rests import LongRest, long_rests_of_part
from app.domain.score.marks.directions import DirectionPlace, RehearsalMark
from app.domain.score.marks.jumps import JumpMarks
from app.domain.score.marks.repeats import RepeatMarks
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Part
from tests.unit.exporters.score_builders import (
    C4,
    full_measure_rest_of,
    measure_of,
    note_of,
    score_of,
)


def rest_bar(index: int) -> Measure:
    return measure_of(index=index, events=(full_measure_rest_of(f"r{index}"),))


def note_bar(index: int) -> Measure:
    return measure_of(index=index, events=(note_of(element_id=f"n{index}", pitch=C4),))


def part_of(*measures: Measure) -> Part:
    return score_of(measures).parts[0]


def test_rest_bars_in_a_row_are_one_long_rest_and_a_single_one_stays() -> None:
    part = part_of(note_bar(0), rest_bar(1), rest_bar(2), rest_bar(3), note_bar(4), rest_bar(5))

    long_rests = long_rests_of_part(part)

    assert long_rests == (LongRest(first_measure_id=part.measures[1].element_id, bar_count=3),)


def test_a_rehearsal_letter_or_a_repeat_sign_ends_the_long_rest_before_it() -> None:
    letter = RehearsalMark(place=DirectionPlace(), text="B")
    part = part_of(
        rest_bar(0),
        rest_bar(1),
        replace(rest_bar(2), directions=(letter,)),
        replace(rest_bar(3), repeat_marks=RepeatMarks(ends_repeat=True)),
        rest_bar(4),
        rest_bar(5),
    )

    long_rests = long_rests_of_part(part)

    assert [(rest.first_measure_id, rest.bar_count) for rest in long_rests] == [
        (part.measures[0].element_id, 2),
        (part.measures[2].element_id, 2),
        (part.measures[4].element_id, 2),
    ]


def test_a_clef_written_again_on_a_new_line_keeps_the_long_rest_together() -> None:
    treble = (StaffClef(staff_number=1, clef=Clef.TREBLE),)
    part = part_of(
        replace(rest_bar(0), printed_clefs=treble),
        rest_bar(1),
        replace(rest_bar(2), printed_clefs=treble),
        rest_bar(3),
    )

    (long_rest,) = long_rests_of_part(part)

    assert long_rest.bar_count == 4


def test_a_bar_with_fine_is_not_hidden_in_a_long_rest() -> None:
    fine_bar = replace(rest_bar(2), jump_marks=JumpMarks(ends_at_fine=True))
    part = part_of(rest_bar(0), rest_bar(1), fine_bar, rest_bar(3))

    long_rests = long_rests_of_part(part)

    assert [rest.bar_count for rest in long_rests] == [2]

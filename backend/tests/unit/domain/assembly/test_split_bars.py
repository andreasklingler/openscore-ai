from dataclasses import replace
from fractions import Fraction

from app.domain.assembly.split_bars import (
    join_split_bars,
)
from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.signatures import (
    TimeSignature,
)
from app.domain.score.marks.closing_bar_line import (
    ClosingBarLine,
)
from app.domain.score.marks.directions import (
    DirectionPlace,
    Dynamic,
    DynamicMark,
)
from app.domain.score.model.events import (
    Rest,
)
from app.domain.score.model.measure import (
    Measure,
)
from app.domain.score.model.score import (
    Score,
)
from tests.support.sample_part_scores import PartNotes, score_of_parts


def one_part(*measures: str) -> Score:
    """A 4/4 part whose first measure is on line 1 and all others on line 2."""
    score = score_of_parts(PartNotes(part_id="P1", name="Tenor", measures=measures))
    (part,) = score.parts
    changed = [
        replace(measure, provenance=replace(measure.provenance, system_number=2))
        for measure in part.measures[1:]
    ]
    first = replace(part.measures[0], printed_time_signature=TimeSignature(beats=4, beat_unit=4))
    return replace(score, parts=(replace(part, measures=(first, *changed)),))


def with_measure(*, score: Score, index: int, measure: Measure) -> Score:
    (part,) = score.parts
    measures = (*part.measures[:index], measure, *part.measures[index + 1 :])
    return replace(score, parts=(replace(part, measures=measures),))


def test_two_halves_over_a_line_break_become_one_bar() -> None:
    joined = join_split_bars(one_part("CD", "EF", "GABC"))

    (part,) = joined.parts
    assert [measure.index for measure in part.measures] == [0, 1]
    assert [len(measure.voices[0].events) for measure in part.measures] == [4, 4]


def test_a_mark_of_the_second_half_moves_behind_the_first() -> None:
    score = one_part("CD", "EF")
    second = score.parts[0].measures[1]
    mark = DynamicMark(place=DirectionPlace(), dynamic=Dynamic.P)
    score = with_measure(score=score, index=1, measure=replace(second, directions=(mark,)))

    (joined,) = join_split_bars(score).parts[0].measures

    assert joined.directions[0].place.offset == Fraction(1, 2)


def test_full_bars_and_halves_on_one_line_stay() -> None:
    full = one_part("CDEF", "GABC")
    halves_on_one_line = one_part("CDEF", "CD", "EF")

    assert join_split_bars(full) == full
    assert join_split_bars(halves_on_one_line) == halves_on_one_line


def test_a_bar_line_sign_keeps_the_halves_apart() -> None:
    score = one_part("CD", "EF")
    first = score.parts[0].measures[0]
    ended = replace(first, closing_bar_line=ClosingBarLine.DOUBLE)
    score = with_measure(score=score, index=0, measure=ended)

    assert join_split_bars(score) == score


def test_a_score_of_several_parts_is_left_as_it_is() -> None:
    score = score_of_parts(
        PartNotes(part_id="P1", name="Soprano", measures=("CD", "EF")),
        PartNotes(part_id="P2", name="Alto", measures=("CD", "EF")),
    )

    assert join_split_bars(score) is score


def test_a_half_with_a_full_measure_rest_is_not_joined() -> None:
    score = one_part("CD", "EF")
    second = score.parts[0].measures[1]
    rest = Rest(
        element_id=ElementId("P1-pg1-m2-v1-r1"),
        duration=Duration(note_value=NoteValue.WHOLE),
        is_full_measure=True,
        provenance=second.provenance,
    )
    voice = replace(second.voices[0], events=(rest,))
    score = with_measure(score=score, index=1, measure=replace(second, voices=(voice,)))

    assert join_split_bars(score) == score

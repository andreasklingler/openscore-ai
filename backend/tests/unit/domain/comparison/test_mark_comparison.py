"""Counting the marks a transcription found."""

from fractions import Fraction

from app.domain.comparison.mark_comparison import (
    ComparedMark,
    MarkCategory,
    MarkCounts,
    count_marks,
    sum_mark_counts,
    words_value,
)
from app.domain.score.basics.score_position import (
    ScorePosition,
)


def _dynamic(*, value: str, measure_index: int = 0) -> ComparedMark:
    position = ScorePosition(measure_index=measure_index, offset=Fraction(0))
    return ComparedMark(category=MarkCategory.DYNAMIC, position=position, value=value)


def test_count_marks_finds_only_the_same_mark_at_the_same_place() -> None:
    transcribed = (_dynamic(value="p"), _dynamic(value="f", measure_index=2))
    answer_key = (_dynamic(value="p"), _dynamic(value="f", measure_index=1))

    counts = count_marks(transcribed=transcribed, answer_key=answer_key)

    assert counts == (
        MarkCounts(
            category=MarkCategory.DYNAMIC,
            matched_count=1,
            transcribed_count=2,
            answer_key_count=2,
        ),
    )


def test_count_marks_matches_a_repeated_mark_as_often_as_both_sides_hold_it() -> None:
    transcribed = (_dynamic(value="p"), _dynamic(value="p"))
    answer_key = (_dynamic(value="p"),)

    (counts,) = count_marks(transcribed=transcribed, answer_key=answer_key)

    assert (counts.matched_count, counts.transcribed_count) == (1, 2)


def test_count_marks_gives_nothing_without_marks() -> None:
    assert count_marks(transcribed=(), answer_key=()) == ()


def test_sum_mark_counts_pools_each_kind() -> None:
    counts = count_marks(transcribed=(_dynamic(value="p"),), answer_key=(_dynamic(value="p"),))

    (total,) = sum_mark_counts([*counts, *counts])

    assert (total.matched_count, total.answer_key_count) == (2, 2)


def test_words_value_ignores_case_and_extra_spaces() -> None:
    assert words_value("  Getragenes   Zeitmaß ") == "getragenes zeitmass"

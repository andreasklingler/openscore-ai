"""Marks of answer keys and of parts, in the comparison."""

from dataclasses import replace

from app.domain.score.directions import DirectionPlace, Dynamic, DynamicMark
from app.domain.score.score import Score
from app.domain.score_comparison import compare_scores, compared_score_from_score
from app.evaluation.answer_key import compared_score_from_answer_key
from app.exporters.music21_export import musicxml_from_score
from tests.sample_scores import score_with_a_short_middle_measure


def _score_with_a_dynamic() -> Score:
    score = score_with_a_short_middle_measure()
    part = score.parts[0]
    mark = DynamicMark(place=DirectionPlace(), dynamic=Dynamic.MF)
    first_measure = replace(part.measures[0], directions=(mark,))
    marked_part = replace(part, measures=(first_measure, *part.measures[1:]))
    return replace(score, parts=(marked_part,))


def test_answer_key_reader_ignores_notation_the_score_cannot_hold() -> None:
    plain = musicxml_from_score(score_with_a_short_middle_measure())
    marked = plain.replace(
        b"</note>",
        b"<notations><articulations><staccatissimo /></articulations></notations></note>",
        1,
    )

    answer_key = compared_score_from_answer_key(marked)

    assert answer_key.parts[0].marks == ()


def test_compare_scores_counts_the_marks_of_a_part_the_ai_did_not_read() -> None:
    marked = _score_with_a_dynamic()
    transcribed = compared_score_from_score(marked)
    unread = replace(transcribed, parts=())

    comparison = compare_scores(transcribed=unread, answer_key=transcribed)

    (dynamics,) = comparison.mark_counts()
    assert (dynamics.matched_count, dynamics.answer_key_count) == (0, 1)

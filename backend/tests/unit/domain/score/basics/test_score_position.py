from fractions import Fraction

from app.domain.score.basics.score_position import ScorePosition


def test_positions_sort_by_measure_index_before_offset() -> None:
    late_in_first_measure = ScorePosition(measure_index=0, offset=Fraction(3, 4))
    start_of_second_measure = ScorePosition(measure_index=1, offset=Fraction(0))

    assert late_in_first_measure < start_of_second_measure

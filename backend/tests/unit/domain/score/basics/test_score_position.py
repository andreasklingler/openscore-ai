from fractions import Fraction

import pytest

from app.domain.score.basics.score_position import (
    ScorePosition,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)


def test_positions_sort_by_measure_index_before_offset() -> None:
    late_in_first_measure = ScorePosition(measure_index=0, offset=Fraction(3, 4))
    start_of_second_measure = ScorePosition(measure_index=1, offset=Fraction(0))

    assert late_in_first_measure < start_of_second_measure


def test_positions_with_equal_fractions_are_equal() -> None:
    half_as_two_quarters = ScorePosition(measure_index=2, offset=Fraction(2, 4))
    half = ScorePosition(measure_index=2, offset=Fraction(1, 2))

    assert half_as_two_quarters == half


def test_position_rejects_negative_measure_index() -> None:
    with pytest.raises(InvalidDomainValueError, match="measure_index"):
        ScorePosition(measure_index=-1, offset=Fraction(0))


def test_position_rejects_negative_offset() -> None:
    with pytest.raises(InvalidDomainValueError, match="offset"):
        ScorePosition(measure_index=0, offset=Fraction(-1, 4))

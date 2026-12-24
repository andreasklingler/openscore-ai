from fractions import Fraction

import pytest

from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)


@pytest.mark.parametrize(
    ("note_value", "dots", "expected_length"),
    [
        (NoteValue.WHOLE, 0, Fraction(1, 1)),
        (NoteValue.HALF, 0, Fraction(1, 2)),
        (NoteValue.QUARTER, 0, Fraction(1, 4)),
        (NoteValue.QUARTER, 1, Fraction(3, 8)),
        (NoteValue.HALF, 2, Fraction(7, 8)),
        (NoteValue.EIGHTH, 1, Fraction(3, 16)),
        (NoteValue.SIXTY_FOURTH, 0, Fraction(1, 64)),
    ],
)
def test_duration_length_is_exact_fraction_of_whole_note(
    note_value: NoteValue, dots: int, expected_length: Fraction
) -> None:
    duration = Duration(note_value=note_value, dots=dots)

    assert duration.length() == expected_length


def test_duration_without_dots_by_default() -> None:
    duration = Duration(note_value=NoteValue.QUARTER)

    assert duration.dots == 0


@pytest.mark.parametrize("dots", [-1, 3])
def test_duration_rejects_dots_outside_zero_to_two(dots: int) -> None:
    with pytest.raises(InvalidDomainValueError, match="dots"):
        Duration(note_value=NoteValue.QUARTER, dots=dots)

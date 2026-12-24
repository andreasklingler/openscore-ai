from fractions import Fraction

import pytest

from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
    TupletRatio,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)

TRIPLET = TupletRatio(actual_notes=3, normal_notes=2)


@pytest.mark.parametrize(
    ("duration", "expected_length"),
    [
        (Duration(note_value=NoteValue.EIGHTH, tuplet=TRIPLET), Fraction(1, 12)),
        (Duration(note_value=NoteValue.QUARTER, dots=1, tuplet=TRIPLET), Fraction(1, 4)),
        (
            Duration(
                note_value=NoteValue.EIGHTH,
                tuplet=TupletRatio(actual_notes=2, normal_notes=3),
            ),
            Fraction(3, 16),
        ),
    ],
)
def test_a_tuplet_scales_the_written_length(duration: Duration, expected_length: Fraction) -> None:
    assert duration.length() == expected_length


@pytest.mark.parametrize(("actual_notes", "normal_notes"), [(2, 2), (0, 2), (3, 0), (16, 2)])
def test_a_ratio_must_be_in_range_and_change_the_length(
    actual_notes: int, normal_notes: int
) -> None:
    with pytest.raises(InvalidDomainValueError):
        TupletRatio(actual_notes=actual_notes, normal_notes=normal_notes)

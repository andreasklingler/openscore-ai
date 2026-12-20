"""A point in musical time, the same across all parts of a score."""

from dataclasses import dataclass
from fractions import Fraction

from app.domain.score.measure import FIRST_MEASURE_INDEX
from app.domain.validation import InvalidDomainValueError, require_at_least

MEASURE_START = Fraction(0)
"""The offset of the first beat of a measure."""


@dataclass(frozen=True, slots=True, kw_only=True, order=True)
class ScorePosition:
    """A point in time: a measure and an offset into it.

    Positions sort in time order: by measure index first, then by offset. Offsets are exact
    fractions, so the same moment in two parts gives equal positions.

    Attributes:
        measure_index: The measure's index, from 0, the same across all parts.
        offset: Time from the start of the measure, as a fraction of a whole note (the unit of
            `Duration.length()`), so beat 3 of a 3/4 measure is offset 1/2.
    """

    measure_index: int
    offset: Fraction

    def __post_init__(self) -> None:
        """Check that the position is not before the first measure or the measure's start."""
        require_at_least(
            field_name="measure_index", value=self.measure_index, minimum=FIRST_MEASURE_INDEX
        )
        if self.offset < MEASURE_START:
            message = f"offset must not be negative, got {self.offset}"
            raise InvalidDomainValueError(message)

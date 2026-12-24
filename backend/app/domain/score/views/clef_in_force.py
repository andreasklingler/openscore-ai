"""The clef at a time within a measure, after the clef changes inside it."""

from dataclasses import dataclass
from fractions import Fraction

from app.domain.score.basics.signatures import (
    Clef,
)
from app.domain.score.marks.directions import (
    ClefChange,
)
from app.domain.score.model.measure import (
    Measure,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class MeasureClefs:
    """The clefs of one staff in one measure.

    Attributes:
        starting_clef: The clef at the start of the measure, `None` while none was printed.
        clef_changes: The clef changes inside the measure, in time order.
    """

    starting_clef: Clef | None
    clef_changes: tuple[ClefChange, ...]

    def clef_at(self, offset: Fraction) -> Clef | None:
        """The clef in force at a time from the start of the measure."""
        clef = self.starting_clef
        for clef_change in self.clef_changes:
            if clef_change.place.offset <= offset:
                clef = clef_change.clef
        return clef


def measure_clefs(
    *, measure: Measure, staff_number: int, starting_clef: Clef | None
) -> MeasureClefs:
    """Collect the clefs of one staff of a measure.

    Args:
        measure: The measure with its directions.
        staff_number: The staff within the part, counted from 1.
        starting_clef: The clef in force at the start of the measure on that staff.
    """
    clef_changes = [
        direction
        for direction in measure.directions
        if isinstance(direction, ClefChange) and direction.place.staff_number == staff_number
    ]
    ordered_changes = tuple(sorted(clef_changes, key=lambda change: change.place.offset))
    return MeasureClefs(starting_clef=starting_clef, clef_changes=ordered_changes)

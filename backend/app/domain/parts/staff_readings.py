"""What one read staff tells about the parts on it, the input of mapping staves to parts.

See the v3 design decisions in docs/spec/roadmap/v3-work-packages.md. Pure domain code.
"""

from dataclasses import dataclass

from app.domain.parts.part_assignment import (
    StaffPosition,
)
from app.domain.score.basics.signatures import (
    Clef,
)
from app.domain.shared.validation import (
    require_at_least,
    require_int_in_range,
)
from app.domain.sheet.layout import (
    BraceGroup,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffReading:
    """A summary of one staff of one system.

    Attributes:
        position: The staff on the sheet.
        part_label: The part name printed at the staff's start, if any.
        clef: The first clef printed on the staff in this system, if any.
        measure_count: How many measures were read, a multi-measure rest counted in full.
        measures_with_notes_count: In how many of them any voice holds a note or chord.
        two_voice_measure_count: In how many of those two voices hold music.
        brace_group: The curly brace joining this staff to neighbours, if the page layout
            found one.
    """

    position: StaffPosition
    part_label: str | None = None
    clef: Clef | None = None
    measure_count: int
    measures_with_notes_count: int
    two_voice_measure_count: int
    brace_group: BraceGroup | None = None

    def __post_init__(self) -> None:
        """Check the counts: two voices only in measures with notes, and those were read."""
        require_at_least(field_name="measure_count", value=self.measure_count, minimum=0)
        require_int_in_range(
            field_name="measures_with_notes_count",
            value=self.measures_with_notes_count,
            allowed_values=range(self.measure_count + 1),
        )
        require_int_in_range(
            field_name="two_voice_measure_count",
            value=self.two_voice_measure_count,
            allowed_values=range(self.measures_with_notes_count + 1),
        )

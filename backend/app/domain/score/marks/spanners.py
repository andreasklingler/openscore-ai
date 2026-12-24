"""Marks that reach from one element to another: slurs and hairpins.

A spanner names its two ends by element id, so it can cross bar lines, systems and pages.
"""

from dataclasses import dataclass
from enum import StrEnum

from app.domain.score.basics.element_id import (
    ElementId,
    require_valid_element_id,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)


class SpannerKind(StrEnum):
    """What reaches from the start to the end."""

    SLUR = "slur"
    CRESCENDO = "crescendo"
    DIMINUENDO = "diminuendo"


class SpannerEndKind(StrEnum):
    """One end of a slur or hairpin as written at an event, before the ends are paired."""

    SLUR_START = "slur_start"
    SLUR_END = "slur_end"
    CRESCENDO_START = "crescendo_start"
    DIMINUENDO_START = "diminuendo_start"
    HAIRPIN_END = "hairpin_end"


@dataclass(frozen=True, slots=True, kw_only=True)
class UnpairedSpannerEnd:
    """A start or end of a slur or hairpin that was read without its partner.

    It is kept so the review can point at it; nothing else reads it.

    Attributes:
        element_id: The note or rest where the end was read.
        kind: Which end it is.
    """

    element_id: ElementId
    kind: SpannerEndKind

    def __post_init__(self) -> None:
        """Check the id format."""
        require_valid_element_id(self.element_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class Spanner:
    """A slur or hairpin.

    Attributes:
        kind: Slur or hairpin.
        start_element_id: The note or rest where it starts.
        end_element_id: The note or rest where it ends. A hairpin may start and end on the same
            long note; a slur may not.
    """

    kind: SpannerKind
    start_element_id: ElementId
    end_element_id: ElementId

    def __post_init__(self) -> None:
        """Check the id formats and that a slur joins two different notes."""
        require_valid_element_id(self.start_element_id)
        require_valid_element_id(self.end_element_id)
        if self.kind == SpannerKind.SLUR and self.start_element_id == self.end_element_id:
            message = f"a slur must join two notes, got {self.start_element_id} twice"
            raise InvalidDomainValueError(message)

"""Marks that reach from one element to another: slurs and hairpins.

A spanner names its two ends by element id, so it can cross bar lines, systems and pages.
"""

from dataclasses import dataclass
from enum import StrEnum

from app.domain.score.element_id import ElementId, require_valid_element_id
from app.domain.validation import InvalidDomainValueError


class SpannerKind(StrEnum):
    """What reaches from the start to the end."""

    SLUR = "slur"
    CRESCENDO = "crescendo"
    DIMINUENDO = "diminuendo"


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

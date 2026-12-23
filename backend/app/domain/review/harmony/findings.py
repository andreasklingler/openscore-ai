"""What the harmony checks report: a note worth a closer look, and why."""

from dataclasses import dataclass
from enum import StrEnum

from app.domain.score.element_id import ElementId


class HarmonyFindingKind(StrEnum):
    """Why a note looks doubtful next to the other parts."""

    OUTSIDE_CHORD = "outside_chord"
    """It keeps what sounds at one moment from being a chord."""
    DOUBLING_DIFFERS = "doubling_differs"
    """It breaks away from a part it otherwise doubles."""
    OUTSIDE_KEY = "outside_key"
    """It is not in the key and no other part has it in that bar."""
    UNUSUAL_LEAP = "unusual_leap"
    """It is reached by a seventh or by more than an octave."""


@dataclass(frozen=True, slots=True, kw_only=True)
class HarmonyFinding:
    """A doubtful note. It is a suspect for a closer look, not a certain mistake.

    Attributes:
        element_id: The note.
        measure_index: The measure where it is doubtful.
        kind: Why.
    """

    element_id: ElementId
    measure_index: int
    kind: HarmonyFindingKind

"""Pitch as step, alteration and octave, like MusicXML, so the spelling survives."""

from dataclasses import dataclass
from enum import StrEnum

from app.domain.validation import require_int_in_range

ALLOWED_ALTERATIONS = range(-2, 3)
"""From double flat (-2) to double sharp (2)."""

ALLOWED_OCTAVES = range(10)
"""Octaves 0 to 9, as in MusicXML."""


class Step(StrEnum):
    """The letter name of a pitch."""

    C = "C"
    D = "D"
    E = "E"
    F = "F"
    G = "G"
    A = "A"
    B = "B"


@dataclass(frozen=True, slots=True, kw_only=True)
class Pitch:
    """A sounding pitch: key signature and earlier accidentals in the measure already applied.

    F sharp and G flat are different pitches here, even though they sound the same.

    Attributes:
        step: The letter name.
        alteration: Semitones up (positive) or down (negative) from the step, -2 to 2.
        octave: Scientific pitch notation, 0 to 9: C4 is middle C.
    """

    step: Step
    alteration: int
    octave: int

    def __post_init__(self) -> None:
        """Check the alteration and the octave."""
        require_int_in_range(
            field_name="alteration", value=self.alteration, allowed_values=ALLOWED_ALTERATIONS
        )
        require_int_in_range(field_name="octave", value=self.octave, allowed_values=ALLOWED_OCTAVES)

"""Written note lengths, and their exact length as a fraction of a whole note."""

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction

from app.domain.validation import require_int_in_range

ALLOWED_DOTS = range(3)
"""No dot, one dot or two dots."""

QUARTER_NOTES_PER_WHOLE_NOTE = 4
"""Our lengths count whole notes; MusicXML tools such as music21 count quarter notes."""


class NoteValue(StrEnum):
    """The written note value, without dots."""

    WHOLE = "whole"
    HALF = "half"
    QUARTER = "quarter"
    EIGHTH = "eighth"
    SIXTEENTH = "sixteenth"
    THIRTY_SECOND = "thirty_second"
    SIXTY_FOURTH = "sixty_fourth"


_UNDOTTED_LENGTHS: dict[NoteValue, Fraction] = {
    NoteValue.WHOLE: Fraction(1, 1),
    NoteValue.HALF: Fraction(1, 2),
    NoteValue.QUARTER: Fraction(1, 4),
    NoteValue.EIGHTH: Fraction(1, 8),
    NoteValue.SIXTEENTH: Fraction(1, 16),
    NoteValue.THIRTY_SECOND: Fraction(1, 32),
    NoteValue.SIXTY_FOURTH: Fraction(1, 64),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Duration:
    """A written duration: a note value and its dots.

    Attributes:
        note_value: The note value without dots.
        dots: Number of dots, 0 to 2.
    """

    note_value: NoteValue
    dots: int = 0

    def __post_init__(self) -> None:
        """Check the number of dots."""
        require_int_in_range(field_name="dots", value=self.dots, allowed_values=ALLOWED_DOTS)

    def length(self) -> Fraction:
        """Return the exact length as a fraction of a whole note, e.g. 3/8 for a dotted quarter.

        Each dot adds half of the previous addition, so n dots multiply the undotted length by
        2 - 1/2**n.
        """
        undotted_length = _UNDOTTED_LENGTHS[self.note_value]
        dot_factor = 2 - Fraction(numerator=1, denominator=2**self.dots)
        return undotted_length * dot_factor

"""Written note lengths, and their exact length as a fraction of a whole note."""

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction

from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_int_in_range,
)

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


ALLOWED_TUPLET_NOTE_COUNTS = range(1, 16)
"""Enough for every tuplet found in printed or handwritten music."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TupletRatio:
    """How a tuplet squeezes notes: `actual_notes` sound in the time of `normal_notes`.

    Attributes:
        actual_notes: The number printed on the tuplet, 3 for a triplet.
        normal_notes: How many notes of the same value they replace, 2 for a triplet.
    """

    actual_notes: int
    normal_notes: int

    def __post_init__(self) -> None:
        """Check both counts and that the ratio changes the length."""
        require_int_in_range(
            field_name="actual_notes",
            value=self.actual_notes,
            allowed_values=ALLOWED_TUPLET_NOTE_COUNTS,
        )
        require_int_in_range(
            field_name="normal_notes",
            value=self.normal_notes,
            allowed_values=ALLOWED_TUPLET_NOTE_COUNTS,
        )
        if self.actual_notes == self.normal_notes:
            raise InvalidDomainValueError("a tuplet must change the length of its notes")

    def length_factor(self) -> Fraction:
        """What the written length is multiplied by, 2/3 for a triplet."""
        return Fraction(numerator=self.normal_notes, denominator=self.actual_notes)


@dataclass(frozen=True, slots=True, kw_only=True)
class Duration:
    """A written duration: a note value, its dots and the tuplet it belongs to.

    Attributes:
        note_value: The note value without dots.
        dots: Number of dots, 0 to 2.
        tuplet: The ratio of the tuplet the note or rest is in, or None outside tuplets.
    """

    note_value: NoteValue
    dots: int = 0
    tuplet: TupletRatio | None = None

    def __post_init__(self) -> None:
        """Check the number of dots."""
        require_int_in_range(field_name="dots", value=self.dots, allowed_values=ALLOWED_DOTS)

    def length(self) -> Fraction:
        """Return the exact length as a fraction of a whole note, e.g. 3/8 for a dotted quarter.

        Each dot adds half of the previous addition, so n dots multiply the undotted length by
        2 - 1/2**n. In a tuplet the result is scaled by its ratio, e.g. 1/12 for a triplet
        eighth.
        """
        undotted_length = _UNDOTTED_LENGTHS[self.note_value]
        dot_factor = 2 - Fraction(numerator=1, denominator=2**self.dots)
        written_length = undotted_length * dot_factor
        if self.tuplet is None:
            return written_length
        return written_length * self.tuplet.length_factor()

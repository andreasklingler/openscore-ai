"""Time signatures, key signatures and clefs, as printed on the page."""

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction

from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
    require_int_in_range,
)

ALLOWED_FIFTHS = range(-7, 8)
"""From seven flats (-7) to seven sharps (7)."""

MINIMUM_BEATS = 1

FIRST_STAFF_NUMBER = 1
"""Staves of a part are counted from 1."""

ALLOWED_BEAT_UNITS = frozenset({1, 2, 4, 8, 16, 32, 64})
"""The note values a time signature's lower number can name."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TimeSignature:
    """A time signature: 3/4 is beats 3, beat_unit 4.

    Attributes:
        beats: The upper number, at least 1.
        beat_unit: The lower number, a power of two from 1 to 64.
    """

    beats: int
    beat_unit: int

    def __post_init__(self) -> None:
        """Check that beats is positive and beat_unit names a note value."""
        require_at_least(field_name="beats", value=self.beats, minimum=MINIMUM_BEATS)
        if self.beat_unit not in ALLOWED_BEAT_UNITS:
            message = f"beat_unit must be one of {sorted(ALLOWED_BEAT_UNITS)}, got {self.beat_unit}"
            raise InvalidDomainValueError(message)

    def measure_length(self) -> Fraction:
        """Return the length of a full measure as a fraction of a whole note: 3/4 for 6/8.

        Returns:
            The number of beats times the length of one beat unit.
        """
        beat_length = Fraction(numerator=1, denominator=self.beat_unit)
        return self.beats * beat_length


@dataclass(frozen=True, slots=True, kw_only=True)
class KeySignature:
    """A key signature as a position on the circle of fifths.

    Attributes:
        fifths: Sharps (positive) or flats (negative), -7 to 7. 2 is D major or B minor.
    """

    fifths: int

    def __post_init__(self) -> None:
        """Check that the key signature has at most seven sharps or flats."""
        require_int_in_range(field_name="fifths", value=self.fifths, allowed_values=ALLOWED_FIFTHS)


class Clef(StrEnum):
    """The clefs v1 can read."""

    TREBLE = "treble"
    BASS = "bass"
    ALTO = "alto"
    TENOR = "tenor"
    TREBLE_OCTAVE_DOWN = "treble_octave_down"


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffClef:
    """A clef printed on one staff of a part.

    A measure holds one per staff, so parts with several staves need no model change.

    Attributes:
        staff_number: The staff within the part, counted from 1.
        clef: The printed clef.
    """

    staff_number: int
    clef: Clef

    def __post_init__(self) -> None:
        """Check that the staff number is counted from 1."""
        require_at_least(
            field_name="staff_number", value=self.staff_number, minimum=FIRST_STAFF_NUMBER
        )

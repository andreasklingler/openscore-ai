"""Marks that stand at a place in a measure instead of on a note: dynamics, words and more.

Each one is placed by its offset from the start of the measure and by its staff.
"""

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction

from app.domain.score.basics.signatures import (
    FIRST_STAFF_NUMBER,
    Clef,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
    require_not_empty,
)

MEASURE_START = Fraction(0)


class Dynamic(StrEnum):
    """A dynamic mark, from very soft to very loud, and the sudden accents."""

    PPP = "ppp"
    PP = "pp"
    P = "p"
    MP = "mp"
    MF = "mf"
    F = "f"
    FF = "ff"
    FFF = "fff"
    SF = "sf"
    SFZ = "sfz"
    FP = "fp"


@dataclass(frozen=True, slots=True, kw_only=True)
class DirectionPlace:
    """Where a direction stands.

    Attributes:
        offset: Time from the start of the measure, as a fraction of a whole note.
        staff_number: The staff within the part, counted from 1.
    """

    offset: Fraction = MEASURE_START
    staff_number: int = FIRST_STAFF_NUMBER

    def __post_init__(self) -> None:
        """Check that the offset lies in the measure and the staff is counted from 1."""
        if self.offset < MEASURE_START:
            message = f"offset must not be negative, got {self.offset}"
            raise InvalidDomainValueError(message)
        require_at_least(
            field_name="staff_number", value=self.staff_number, minimum=FIRST_STAFF_NUMBER
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class DynamicMark:
    """A dynamic such as `mf`.

    Attributes:
        place: Where it stands.
        dynamic: The mark.
    """

    place: DirectionPlace
    dynamic: Dynamic


@dataclass(frozen=True, slots=True, kw_only=True)
class WordsMark:
    """Tempo or expression words, e.g. "Getragenes Zeitmaß".

    Attributes:
        place: Where they stand.
        text: The words as written.
    """

    place: DirectionPlace
    text: str

    def __post_init__(self) -> None:
        """Check that there are words."""
        require_not_empty(field_name="text", values=self.text.strip())


@dataclass(frozen=True, slots=True, kw_only=True)
class RehearsalMark:
    """A letter or number that names a place in the piece, e.g. "E".

    Attributes:
        place: Where it stands.
        text: The letter or number.
    """

    place: DirectionPlace
    text: str

    def __post_init__(self) -> None:
        """Check that there is a letter or number."""
        require_not_empty(field_name="text", values=self.text.strip())


@dataclass(frozen=True, slots=True, kw_only=True)
class ClefChange:
    """A new clef inside a measure. A clef at the start of a measure is a printed clef.

    Attributes:
        place: Where it stands, after the start of the measure.
        clef: The clef from here on.
    """

    place: DirectionPlace
    clef: Clef

    def __post_init__(self) -> None:
        """Check that the change is not at the start of the measure."""
        if self.place.offset == MEASURE_START:
            message = "a clef at the start of a measure is a printed clef, not a clef change"
            raise InvalidDomainValueError(message)


type Direction = DynamicMark | WordsMark | RehearsalMark | ClefChange
"""One mark placed in a measure."""

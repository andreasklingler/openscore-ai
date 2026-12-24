"""The words sung to a note: one syllable per verse."""

from dataclasses import dataclass
from enum import StrEnum

from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
)

FIRST_VERSE_NUMBER = 1


class Syllabic(StrEnum):
    """Where a syllable stands in its word, as MusicXML names it."""

    SINGLE = "single"
    """The whole word."""
    BEGIN = "begin"
    """The first syllable of a word."""
    MIDDLE = "middle"
    """Neither the first nor the last syllable of a word."""
    END = "end"
    """The last syllable of a word."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Lyric:
    """The syllable a note is sung on in one verse.

    Notes that hold a syllable on (a melisma) have no lyric of their own.

    Attributes:
        verse_number: The verse, counted from 1 from the top line of words.
        text: The syllable as written, without the hyphen that joins it to the next one.
        syllabic: Where the syllable stands in its word.
    """

    verse_number: int = FIRST_VERSE_NUMBER
    text: str
    syllabic: Syllabic

    def __post_init__(self) -> None:
        """Check the verse number and that there is a printable syllable."""
        require_at_least(
            field_name="verse_number", value=self.verse_number, minimum=FIRST_VERSE_NUMBER
        )
        if not self.text.strip():
            message = "the text of a lyric must not be blank"
            raise InvalidDomainValueError(message)
        if not self.text.isprintable():
            message = "the text of a lyric must not hold control characters"
            raise InvalidDomainValueError(message)

"""The words sung to a note: one syllable per verse."""

from dataclasses import dataclass
from enum import StrEnum

from app.domain.shared.validation import InvalidDomainValueError, require_at_least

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


HYPHEN = "-"
"""Joins a syllable to the rest of its word, as written by the user."""

_SYLLABIC_BY_HYPHENS = {
    (False, False): Syllabic.SINGLE,
    (False, True): Syllabic.BEGIN,
    (True, True): Syllabic.MIDDLE,
    (True, False): Syllabic.END,
}
"""By whether a hyphen stands before and after the syllable."""


def written_syllable(lyrics: tuple[Lyric, ...], *, verse_number: int = FIRST_VERSE_NUMBER) -> str:
    """The syllable of a verse as written, e.g. `Ky-`, `-ri-`, `-e`; empty if none."""
    for lyric in lyrics:
        if lyric.verse_number == verse_number:
            has_hyphen_before = lyric.syllabic in (Syllabic.MIDDLE, Syllabic.END)
            has_hyphen_after = lyric.syllabic in (Syllabic.BEGIN, Syllabic.MIDDLE)
            prefix = HYPHEN if has_hyphen_before else ""
            suffix = HYPHEN if has_hyphen_after else ""
            return f"{prefix}{lyric.text}{suffix}"
    return ""


def further_syllables(lyrics: tuple[Lyric, ...]) -> tuple[str, ...]:
    """The syllables from the second verse to the last one the note has; empty for a gap."""
    last_verse = max((each.verse_number for each in lyrics), default=FIRST_VERSE_NUMBER)
    verses = range(FIRST_VERSE_NUMBER + 1, last_verse + 1)
    return tuple(written_syllable(lyrics=lyrics, verse_number=verse) for verse in verses)


def changed_verse(*, before: tuple[Lyric, ...], after: tuple[Lyric, ...]) -> int:
    """The first verse whose syllable differs; the first verse if none does."""
    verses = sorted({each.verse_number for each in (*before, *after)})
    for verse in verses:
        written_before = written_syllable(lyrics=before, verse_number=verse)
        if written_before != written_syllable(lyrics=after, verse_number=verse):
            return verse
    return FIRST_VERSE_NUMBER


def lyrics_with_written_syllable(
    *, lyrics: tuple[Lyric, ...], syllable: str, verse_number: int = FIRST_VERSE_NUMBER
) -> tuple[Lyric, ...]:
    """The lyrics with this syllable in the verse; an empty one removes the verse's syllable.

    Raises:
        InvalidDomainValueError: If there are only hyphens or control characters.
    """
    other_verses = tuple(each for each in lyrics if each.verse_number != verse_number)
    written = syllable.strip()
    if not written:
        return other_verses
    hyphens = (written.startswith(HYPHEN), written.endswith(HYPHEN))
    changed = Lyric(
        verse_number=verse_number,
        text=written.strip(HYPHEN).strip(),
        syllabic=_SYLLABIC_BY_HYPHENS[hyphens],
    )
    return tuple(sorted((*other_verses, changed), key=lambda each: each.verse_number))

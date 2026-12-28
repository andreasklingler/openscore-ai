"""Syllables as the user writes them, with hyphens."""

import pytest

from app.domain.score.marks.lyrics import (
    Lyric,
    Syllabic,
    lyrics_with_written_syllable,
    written_syllable,
)
from app.domain.shared.validation import InvalidDomainValueError


@pytest.mark.parametrize("syllable", ["Lord", "Ky-", "-ri-", "-e"])
def test_the_hyphens_say_where_the_syllable_stands(syllable: str) -> None:
    lyrics = lyrics_with_written_syllable(lyrics=(), syllable=syllable)

    assert written_syllable(lyrics) == syllable


def test_an_empty_syllable_removes_the_first_verse_only() -> None:
    second_verse = Lyric(verse_number=2, text="la", syllabic=Syllabic.SINGLE)
    first_verse = Lyric(text="Lord", syllabic=Syllabic.SINGLE)

    lyrics = lyrics_with_written_syllable(lyrics=(first_verse, second_verse), syllable=" ")

    assert lyrics == (second_verse,)


def test_hyphens_alone_are_no_syllable() -> None:
    with pytest.raises(InvalidDomainValueError):
        lyrics_with_written_syllable(lyrics=(), syllable="-")

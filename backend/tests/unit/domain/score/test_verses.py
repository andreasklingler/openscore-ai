"""Syllables of further verses."""

from app.domain.score.marks.lyrics import (
    Lyric,
    Syllabic,
    changed_verse,
    further_syllables,
    lyrics_with_written_syllable,
)

FIRST = Lyric(verse_number=1, text="Ky", syllabic=Syllabic.BEGIN)
THIRD = Lyric(verse_number=3, text="lux", syllabic=Syllabic.SINGLE)


def test_further_verses_keep_their_place_with_a_gap() -> None:
    assert further_syllables((FIRST, THIRD)) == ("", "lux")
    assert further_syllables((FIRST,)) == ()


def test_a_verse_is_written_between_the_others() -> None:
    lyrics = lyrics_with_written_syllable(lyrics=(FIRST, THIRD), syllable="et", verse_number=2)

    assert [each.verse_number for each in lyrics] == [1, 2, 3]
    assert changed_verse(before=(FIRST, THIRD), after=lyrics) == 2

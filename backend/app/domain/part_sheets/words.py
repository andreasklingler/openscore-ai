"""Check the words of the score against the part sheets, bar by bar.

A bar of the score without any words takes those of the matched sheet. Where both have words and
they differ, the user decides. Punctuation, capitals and the split into syllables' hyphens are
not differences.
"""

from dataclasses import dataclass, replace

from app.domain.part_sheets.comparison import (
    EventPair,
    PairedBar,
    PartComparison,
    paired_bars_from_scores,
)
from app.domain.review.apply_fix import apply_score_edit
from app.domain.review.edits import SetLyrics
from app.domain.score.events import Event, notes_of_event
from app.domain.score.lyrics import Lyric
from app.domain.score.score import Score

type BarWords = tuple[tuple[int, str], ...]
"""The verse and bare syllable of each word sung in a bar, in order."""


@dataclass(frozen=True, slots=True, kw_only=True)
class WordDifference:
    """A bar whose words the score and a sheet do not agree on.

    Attributes:
        bar: The paired bar.
        score_text: The words of the score in that bar.
        sheet_text: The words of the sheet there.
        edits: What gives the score the words of the sheet.
    """

    bar: PairedBar
    score_text: str
    sheet_text: str
    edits: tuple[SetLyrics, ...]


def score_with_words_from_sheets(*, comparisons: tuple[PartComparison, ...]) -> Score:
    """Fill every bar without words from the first matched sheet that has words for it.

    Args:
        comparisons: One per confirmed sheet, all with the same score.

    Returns:
        The score with the filled bars; the score itself is not changed.

    Raises:
        ValueError: If there is no comparison, so there is no score to fill.
    """
    if not comparisons:
        message = "at least one comparison is needed"
        raise ValueError(message)
    score = comparisons[0].score
    for comparison in comparisons:
        for bar in paired_bars_from_scores(replace(comparison, score=score)):
            if _words(_score_events(bar)):
                continue
            for edit in _edits_taking_the_sheet_words(bar):
                if edit.lyrics:
                    score = apply_score_edit(score=score, edit=edit)
    return score


def word_differences(comparison: PartComparison) -> tuple[WordDifference, ...]:
    """The bars where both have words and they differ."""
    differences: list[WordDifference] = []
    for bar in paired_bars_from_scores(comparison):
        score_words = _words(_score_events(bar))
        sheet_words = _words(tuple(pair.sheet_event for pair in bar.pairs))
        if not score_words or not sheet_words or score_words == sheet_words:
            continue
        differences.append(
            WordDifference(
                bar=bar,
                score_text=_text_of(score_words),
                sheet_text=_text_of(sheet_words),
                edits=_edits_taking_the_sheet_words(bar),
            )
        )
    return tuple(differences)


def _score_events(bar: PairedBar) -> tuple[Event, ...]:
    return tuple(pair.score_event for pair in bar.pairs)


def _lyrics_of_event(event: Event) -> tuple[Lyric, ...]:
    """The words of a note, or of the first note of a chord that has any."""
    return next((note.lyrics for note in notes_of_event(event) if note.lyrics), ())


def _words(events: tuple[Event, ...]) -> BarWords:
    return tuple(
        (lyric.verse_number, bare_text)
        for event in events
        for lyric in _lyrics_of_event(event)
        if (bare_text := "".join(filter(str.isalnum, lyric.text)).casefold())
    )


def _text_of(words: BarWords) -> str:
    return " ".join(text for _, text in words)


def _edits_taking_the_sheet_words(bar: PairedBar) -> tuple[SetLyrics, ...]:
    """One edit per paired note whose words are not the sheet's."""
    return tuple(edit for pair in bar.pairs for edit in _edits_of_pair(pair))


def _edits_of_pair(pair: EventPair) -> tuple[SetLyrics, ...]:
    sheet_lyrics = _lyrics_of_event(pair.sheet_event)
    return tuple(
        SetLyrics(element_id=note.element_id, lyrics=sheet_lyrics)
        for note in notes_of_event(pair.score_event)
        if note.lyrics != sheet_lyrics
    )

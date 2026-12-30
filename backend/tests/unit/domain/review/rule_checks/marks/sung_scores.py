"""One bar of quarter notes with words and slurs, for the checks of marks."""

from dataclasses import replace

from app.domain.review.rule_checks.basics.check_context import CheckContext
from app.domain.score.marks.lyrics import lyrics_with_written_syllable
from app.domain.score.marks.spanners import Spanner
from app.domain.score.model.events import Note
from tests.unit.domain.review.rule_checks.score_builders import (
    context_of,
    measure_with_events,
    quarter_note,
    score_of,
)


def context_of_sung_bar(*syllables: str, spanners: tuple[Spanner, ...] = ()) -> CheckContext:
    """A bar with one note per syllable; an empty one leaves its note without a word."""
    notes = tuple(_sung_note(number=number, syllable=each) for number, each in enumerate(syllables))
    score = score_of(measure_with_events(index=0, events=notes))
    part = replace(score.parts[0], spanners=spanners)
    return context_of(replace(score, parts=(part,)))


def _sung_note(*, number: int, syllable: str) -> Note:
    note = quarter_note(f"P1-pg1-m1-v1-e{number + 1}")
    return replace(note, lyrics=lyrics_with_written_syllable(lyrics=(), syllable=syllable))

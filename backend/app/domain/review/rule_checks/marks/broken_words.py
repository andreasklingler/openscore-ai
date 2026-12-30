"""Check: the syllables of a word must follow each other.

A hyphen says that the word goes on. A word that stops at its hyphen, or a syllable that
continues no word, was probably misread.

Only the first voice of a part is read: a second voice comes and goes, and takes words over from
the first one.
"""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import chain

from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import (
    BROKEN_WORDS_CHECK_NAME,
    IssueLevel,
    ReviewIssue,
)
from app.domain.review.rule_checks.basics.check_context import CheckContext
from app.domain.review.rule_checks.marks.sung_notes import SungNote, sung_notes_of_line
from app.domain.score.marks.lyrics import Lyric, Syllabic, written_syllable
from app.domain.score.model.measure import NO_JUMP_MARKS, NO_REPEAT_MARKS
from app.domain.score.model.score import Score

_OPENING = frozenset({Syllabic.BEGIN, Syllabic.MIDDLE})
_CONTINUING = frozenset({Syllabic.MIDDLE, Syllabic.END})


@dataclass(frozen=True, slots=True, kw_only=True)
class _Syllable:
    sung: SungNote
    lyric: Lyric

    @property
    def page_number(self) -> int:
        return self.sung.note.provenance.page_number


@dataclass(frozen=True, slots=True, kw_only=True)
class _Surroundings:
    """What can explain a break in a word."""

    failed_page_numbers: frozenset[int]
    turn_indexes: frozenset[int]
    """The bars with a repeat sign, ending or jump, where the next syllable is elsewhere."""

    def explains_break(self, *, earlier: _Syllable | None, later: _Syllable | None) -> bool:
        """Whether a missing syllable may be on a failed page or past a turn."""
        first_index = 0 if earlier is None else earlier.sung.measure_index
        earlier_page = 0 if earlier is None else earlier.page_number
        has_turn = any(
            index >= first_index and (later is None or index <= later.sung.measure_index)
            for index in self.turn_indexes
        )
        has_failed_page = any(
            page > earlier_page and (later is None or page < later.page_number)
            for page in self.failed_page_numbers
        )
        return has_turn or has_failed_page


def check_broken_words(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find words with a missing syllable, per part and verse.

    A break that a repeat, a jump or a page that could not be read explains is not reported.

    Args:
        context: The score, settings and views to check.

    Returns:
        One element issue per break, on the note of the syllable that stands alone.
    """
    surroundings = _Surroundings(
        failed_page_numbers=context.failed_page_numbers,
        turn_indexes=_turn_indexes(context.score),
    )
    issues: list[ReviewIssue] = []
    for part_views in context.part_views:
        for voice_line in part_views.voice_lines[:1]:
            issues.extend(
                _line_issues(surroundings=surroundings, notes=sung_notes_of_line(voice_line))
            )
    return tuple(issues)


def _turn_indexes(score: Score) -> frozenset[int]:
    """The signs of all parts count: the reader may have found them in one part only."""
    measures = chain.from_iterable(part.measures for part in score.parts)
    return frozenset(
        measure.index
        for measure in measures
        if measure.repeat_marks != NO_REPEAT_MARKS or measure.jump_marks != NO_JUMP_MARKS
    )


def _line_issues(
    *, surroundings: _Surroundings, notes: Iterator[SungNote]
) -> Iterator[ReviewIssue]:
    for verse in _verses(notes):
        yield from _verse_issues(surroundings=surroundings, syllables=verse)


def _verses(notes: Iterator[SungNote]) -> Iterator[list[_Syllable]]:
    syllables_by_verse: defaultdict[int, list[_Syllable]] = defaultdict(list)
    for sung in notes:
        for lyric in sung.note.lyrics:
            syllables_by_verse[lyric.verse_number].append(_Syllable(sung=sung, lyric=lyric))
    yield from syllables_by_verse.values()


def _verse_issues(
    *, surroundings: _Surroundings, syllables: list[_Syllable]
) -> Iterator[ReviewIssue]:
    previous: _Syllable | None = None
    for syllable in syllables:
        is_open = previous is not None and previous.lyric.syllabic in _OPENING
        continues = syllable.lyric.syllabic in _CONTINUING
        is_explained = surroundings.explains_break(earlier=previous, later=syllable)
        is_left_unfinished = is_open and not continues
        is_missing_its_start = continues and not is_open
        if previous is not None and is_left_unfinished and not is_explained:
            yield _unfinished_issue(previous)
        if is_missing_its_start and not is_explained:
            yield _unstarted_issue(syllable)
        previous = syllable
    if previous is None or previous.lyric.syllabic not in _OPENING:
        return
    if not surroundings.explains_break(earlier=previous, later=None):
        yield _unfinished_issue(previous)


def _unfinished_issue(syllable: _Syllable) -> ReviewIssue:
    message = f"The word of “{_written(syllable)}” is not finished."
    return _issue(syllable=syllable, finding="unfinished", message=message)


def _unstarted_issue(syllable: _Syllable) -> ReviewIssue:
    message = f"The word of “{_written(syllable)}” has no beginning."
    return _issue(syllable=syllable, finding="unstarted", message=message)


def _written(syllable: _Syllable) -> str:
    return written_syllable(lyrics=(syllable.lyric,), verse_number=syllable.lyric.verse_number)


def _issue(*, syllable: _Syllable, finding: str, message: str) -> ReviewIssue:
    element_id = syllable.sung.note.element_id
    finding_key = f"verse{syllable.lyric.verse_number}-{finding}"
    return ReviewIssue(
        issue_id=issue_id_for_element(
            check_name=BROKEN_WORDS_CHECK_NAME, target_id=element_id, finding_key=finding_key
        ),
        check_name=BROKEN_WORDS_CHECK_NAME,
        level=IssueLevel.ELEMENT,
        target_id=element_id,
        page_number=syllable.page_number,
        message=message,
    )

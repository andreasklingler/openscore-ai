"""Check: the syllables of a word must follow each other.

A hyphen says that the word goes on. A word that stops at its hyphen, or a syllable that
continues no word, was probably misread.
"""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

from app.domain.review.model.issue_id import issue_id_for_element
from app.domain.review.model.issues import BROKEN_WORDS_CHECK_NAME, IssueLevel, ReviewIssue
from app.domain.review.rule_checks.basics.check_context import CheckContext
from app.domain.review.rule_checks.marks.sung_notes import notes_of_line
from app.domain.score.marks.lyrics import Lyric, Syllabic, written_syllable
from app.domain.score.model.events import Note

_OPENING = frozenset({Syllabic.BEGIN, Syllabic.MIDDLE})
_CONTINUING = frozenset({Syllabic.MIDDLE, Syllabic.END})


@dataclass(frozen=True, slots=True, kw_only=True)
class _Syllable:
    note: Note
    lyric: Lyric

    @property
    def page_number(self) -> int:
        return self.note.provenance.page_number


def check_broken_words(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find words with a missing syllable, per voice and verse.

    A break next to a page that could not be read is not reported: the syllable may be there.

    Args:
        context: The score, settings and views to check.

    Returns:
        One element issue per break, on the note of the syllable that stands alone.
    """
    issues: list[ReviewIssue] = []
    for part_views in context.part_views:
        for voice_line in part_views.voice_lines:
            for verse in _verses(notes_of_line(voice_line)):
                issues.extend(_verse_issues(context=context, syllables=verse))
    return tuple(issues)


def _verses(notes: Iterator[Note]) -> Iterator[list[_Syllable]]:
    syllables_by_verse: defaultdict[int, list[_Syllable]] = defaultdict(list)
    for note in notes:
        for lyric in note.lyrics:
            syllables_by_verse[lyric.verse_number].append(_Syllable(note=note, lyric=lyric))
    yield from syllables_by_verse.values()


def _verse_issues(*, context: CheckContext, syllables: list[_Syllable]) -> Iterator[ReviewIssue]:
    open_syllable: _Syllable | None = None
    for syllable in syllables:
        continues = syllable.lyric.syllabic in _CONTINUING
        if open_syllable is not None and not continues:
            yield from _unfinished_issues(
                context=context, syllable=open_syllable, next_page_number=syllable.page_number
            )
        if open_syllable is None and continues:
            yield from _unstarted_issues(context=context, syllable=syllable)
        is_opening = syllable.lyric.syllabic in _OPENING
        open_syllable = syllable if is_opening else None
    if open_syllable is not None:
        yield from _unfinished_issues(
            context=context, syllable=open_syllable, next_page_number=None
        )


def _unfinished_issues(
    *, context: CheckContext, syllable: _Syllable, next_page_number: int | None
) -> Iterator[ReviewIssue]:
    is_explained = context.has_failed_page_between(
        earlier_page_number=syllable.page_number, later_page_number=next_page_number
    )
    if not is_explained:
        message = f"The word of “{_written(syllable)}” is not finished."
        yield _issue(syllable=syllable, finding="unfinished", message=message)


def _unstarted_issues(*, context: CheckContext, syllable: _Syllable) -> Iterator[ReviewIssue]:
    # Without the syllable before it, any failed page earlier on may have held it.
    is_explained = any(page < syllable.page_number for page in context.failed_page_numbers)
    if not is_explained:
        message = f"The word of “{_written(syllable)}” has no beginning."
        yield _issue(syllable=syllable, finding="unstarted", message=message)


def _written(syllable: _Syllable) -> str:
    return written_syllable(lyrics=(syllable.lyric,), verse_number=syllable.lyric.verse_number)


def _issue(*, syllable: _Syllable, finding: str, message: str) -> ReviewIssue:
    element_id = syllable.note.element_id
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

"""Check: a slur holds one syllable, so no new one should start inside it."""

from collections.abc import Iterator

from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import (
    SLURRED_SYLLABLE_CHECK_NAME,
    IssueLevel,
    ReviewIssue,
)
from app.domain.review.rule_checks.basics.check_context import CheckContext, PartViews
from app.domain.review.rule_checks.marks.sung_notes import SungNote, sung_notes_of_line
from app.domain.score.basics.element_id import ElementId
from app.domain.score.marks.lyrics import FIRST_VERSE_NUMBER
from app.domain.score.marks.spanners import Spanner, SpannerKind
from app.domain.score.model.events import Note


def check_slurred_syllable(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find slurs with a syllable on a note after their first one.

    The slur, or the place of the word, was probably misread.

    Args:
        context: The score, settings and views to check.

    Returns:
        At most one element issue per slur, on the first such note.
    """
    issues: list[ReviewIssue] = []
    for part_views in context.part_views:
        slurs = [each for each in part_views.part.spanners if each.kind == SpannerKind.SLUR]
        for slur in slurs:
            issues.extend(_slur_issues(part_views=part_views, slur=slur))
    return tuple(issues)


def _slur_issues(*, part_views: PartViews, slur: Spanner) -> Iterator[ReviewIssue]:
    for note in _notes_inside(part_views=part_views, slur=slur):
        # Further verses may split a slur, which is then printed dashed.
        if any(lyric.verse_number == FIRST_VERSE_NUMBER for lyric in note.lyrics):
            yield _issue(note=note, slur=slur)
            return


def _notes_inside(*, part_views: PartViews, slur: Spanner) -> list[Note]:
    """The notes after the slur's first one up to its last one, in the same voice."""
    for voice_line in part_views.voice_lines:
        sung_notes = list(sung_notes_of_line(voice_line))
        start = _position_of(element_id=slur.start_element_id, sung_notes=sung_notes)
        end = _position_of(element_id=slur.end_element_id, sung_notes=sung_notes)
        # A slur that runs backwards or misses an end has its own check.
        if start is not None and end is not None:
            return [sung.note for sung in sung_notes[start + 1 : end + 1]]
    return []


def _position_of(*, element_id: ElementId, sung_notes: list[SungNote]) -> int | None:
    for position, sung in enumerate(sung_notes):
        if element_id in sung.element_ids:
            return position
    return None


def _issue(*, note: Note, slur: Spanner) -> ReviewIssue:
    return ReviewIssue(
        issue_id=issue_id_for_element(
            check_name=SLURRED_SYLLABLE_CHECK_NAME,
            target_id=note.element_id,
            finding_key=f"{slur.start_element_id}-{slur.end_element_id}",
        ),
        check_name=SLURRED_SYLLABLE_CHECK_NAME,
        level=IssueLevel.ELEMENT,
        target_id=note.element_id,
        page_number=note.provenance.page_number,
        message="A new syllable starts inside a slur, which usually holds one syllable.",
    )

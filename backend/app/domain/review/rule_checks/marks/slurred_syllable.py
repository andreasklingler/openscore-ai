"""Check: a slur holds one syllable, so no new one should start inside it."""

from collections.abc import Iterator

from app.domain.review.model.issue_id import issue_id_for_element
from app.domain.review.model.issues import SLURRED_SYLLABLE_CHECK_NAME, IssueLevel, ReviewIssue
from app.domain.review.rule_checks.basics.check_context import CheckContext, PartViews
from app.domain.review.rule_checks.marks.sung_notes import notes_of_line
from app.domain.score.basics.element_id import ElementId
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
        if note.lyrics:
            yield _issue(note=note, slur=slur)
            return


def _notes_inside(*, part_views: PartViews, slur: Spanner) -> list[Note]:
    """The notes after the slur's first one up to its last one, in the same voice."""
    for voice_line in part_views.voice_lines:
        notes = list(notes_of_line(voice_line))
        ids = [note.element_id for note in notes]
        if _holds_in_order(ids=ids, slur=slur):
            start = ids.index(slur.start_element_id)
            end = ids.index(slur.end_element_id)
            return notes[start + 1 : end + 1]
    return []


def _holds_in_order(*, ids: list[ElementId], slur: Spanner) -> bool:
    """Whether the line has both ends, the start first; other slurs have their own check."""
    has_both_ends = slur.start_element_id in ids and slur.end_element_id in ids
    return has_both_ends and ids.index(slur.start_element_id) < ids.index(slur.end_element_id)


def _issue(*, note: Note, slur: Spanner) -> ReviewIssue:
    return ReviewIssue(
        issue_id=issue_id_for_element(
            check_name=SLURRED_SYLLABLE_CHECK_NAME,
            target_id=note.element_id,
            finding_key=slur.start_element_id,
        ),
        check_name=SLURRED_SYLLABLE_CHECK_NAME,
        level=IssueLevel.ELEMENT,
        target_id=note.element_id,
        page_number=note.provenance.page_number,
        message="A new syllable starts inside a slur, which usually holds one syllable.",
    )

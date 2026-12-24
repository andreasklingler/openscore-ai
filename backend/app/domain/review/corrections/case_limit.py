"""Keep the review short: only the most important issues stay cases for the user.

The others are settled: the score stays as read, and they are listed with what the app has
handled, where their fixes can still be taken.
"""

from dataclasses import dataclass, replace

from app.domain.review.model.issue_id import (
    IssueId,
)
from app.domain.review.model.issues import (
    IssueLevel,
    ReviewIssue,
    SuggestedFix,
)

LEFT_AS_READ_PREFIX = "Left as read to keep the review short. "

_CHECKS_MOST_IMPORTANT_FIRST = (
    "measure_duration",
    "part_sheet_bar",
    "part_sheet_note",
    "note_head_position",
    "low_confidence",
)
"""Checks not named here come after these, and differing sung words come last."""
_LEAST_IMPORTANT_CHECK = "part_sheet_words"


@dataclass(frozen=True, slots=True, kw_only=True)
class CaseLimit:
    """How many cases a whole review may ask the user.

    Attributes:
        max_cases: The most cases, those already decided included.
        decided_count: How many issues the user has decided on.
        unsure_issue_ids: Issues the AI could not settle; they are asked first.
    """

    max_cases: int
    decided_count: int
    unsure_issue_ids: frozenset[IssueId] = frozenset()


def issues_within_case_limit(
    *, issues: tuple[ReviewIssue, ...], limit: CaseLimit
) -> tuple[ReviewIssue, ...]:
    """Settle the least important open cases, so the user is asked at most `max_cases` times.

    A missing or unreadable page is always a case. Every decision uses up one of the cases,
    so deciding one never brings up a new one.

    Returns:
        The same issues in the same order, the ones over the limit marked as settled.
    """
    cases = [issue for issue in issues if not issue.is_handled_automatically]
    page_case_count = sum(issue.level is IssueLevel.PAGE for issue in cases)
    free_count = max(limit.max_cases - limit.decided_count - page_case_count, 0)
    ranked = sorted(
        (issue for issue in cases if issue.level is not IssueLevel.PAGE),
        key=lambda issue: _importance(issue=issue, limit=limit),
    )
    over_limit = {issue.issue_id for issue in ranked[free_count:]}
    return tuple(
        _left_as_read(issue) if issue.issue_id in over_limit else issue for issue in issues
    )


def _importance(*, issue: ReviewIssue, limit: CaseLimit) -> tuple[int, int, int, IssueId]:
    """Sorts the most important first: unsure, then by check, then by how much a fix changes."""
    is_settled_by_ai = issue.issue_id not in limit.unsure_issue_ids
    fix = issue.suggested_action
    changed_places = len(fix.edits) if isinstance(fix, SuggestedFix) else 0
    return (int(is_settled_by_ai), _check_rank(issue.check_name), -changed_places, issue.issue_id)


def _check_rank(check_name: str) -> int:
    if check_name == _LEAST_IMPORTANT_CHECK:
        return len(_CHECKS_MOST_IMPORTANT_FIRST) + 1
    if check_name in _CHECKS_MOST_IMPORTANT_FIRST:
        return _CHECKS_MOST_IMPORTANT_FIRST.index(check_name)
    return len(_CHECKS_MOST_IMPORTANT_FIRST)


def _left_as_read(issue: ReviewIssue) -> ReviewIssue:
    return replace(issue, message=f"{LEFT_AS_READ_PREFIX}{issue.message}", is_settled=True)

"""The open issues of a review, in the order the review screen shows them.

Order: page issues first, by page; then element, measure and part issues by page and position;
then score issues. Ties are broken by issue id, so the order is the same on every check run.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import IntEnum
from typing import assert_never

from app.domain.review.model.issue_id import (
    IssueId,
)
from app.domain.review.model.issues import (
    IssueLevel,
    ReviewIssue,
)
from app.domain.score.basics.provenance import (
    FIRST_PAGE_NUMBER,
)
from app.domain.score.basics.score_position import (
    FIRST_MEASURE_INDEX,
    MEASURE_START,
    ScorePosition,
)

# Stands in for a missing page or position. Never compared with a real one: the `is_without_*`
# field before it already sorts an issue without a page or position after those with one.
_PLACEHOLDER_PAGE_NUMBER = FIRST_PAGE_NUMBER
_PLACEHOLDER_POSITION = ScorePosition(measure_index=FIRST_MEASURE_INDEX, offset=MEASURE_START)


class _IssueGroup(IntEnum):
    """The three blocks of the issue list, in the order they are shown."""

    PAGE = 0
    IN_THE_SCORE = 1
    WHOLE_SCORE = 2


@dataclass(frozen=True, slots=True, kw_only=True, order=True)
class _IssueSortKey:
    """Where an issue goes in the list; compared field by field, in this order."""

    group: _IssueGroup
    is_without_page: bool
    page_number: int
    is_without_position: bool
    position: ScorePosition
    issue_id: IssueId


def open_issues_in_review_order(
    *, issues: Iterable[ReviewIssue], decided_issue_ids: frozenset[IssueId]
) -> tuple[ReviewIssue, ...]:
    """Hide the issues that already have a decision and sort the rest for the review screen.

    Args:
        issues: The issues of every review layer and the page issues, in any order.
        decided_issue_ids: The ids of the issues the user has decided on.

    Returns:
        The open issues: page issues by page, then the others by page and position, then
        score issues.
    """
    open_issues = [issue for issue in issues if issue.issue_id not in decided_issue_ids]
    sorted_issues = sorted(open_issues, key=_sort_key)
    return tuple(sorted_issues)


def _sort_key(issue: ReviewIssue) -> _IssueSortKey:
    page_number = _PLACEHOLDER_PAGE_NUMBER if issue.page_number is None else issue.page_number
    position = _PLACEHOLDER_POSITION if issue.position is None else issue.position
    return _IssueSortKey(
        group=_issue_group(issue.level),
        is_without_page=issue.page_number is None,
        page_number=page_number,
        is_without_position=issue.position is None,
        position=position,
        issue_id=issue.issue_id,
    )


def _issue_group(level: IssueLevel) -> _IssueGroup:
    match level:
        case IssueLevel.PAGE:
            return _IssueGroup.PAGE
        case IssueLevel.ELEMENT | IssueLevel.MEASURE | IssueLevel.PART:
            return _IssueGroup.IN_THE_SCORE
        case IssueLevel.SCORE:
            return _IssueGroup.WHOLE_SCORE
        case _:
            assert_never(level)

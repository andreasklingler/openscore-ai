"""Rules for deciding on one open issue: which issue it is, and whether the decision fits it.

The review service calls these in order: find the open issue by id, refuse page issues (they
are decided by a page retry), and for an accept take the issue's own suggested fix. The fix
always comes from the issue the server found, never from the browser.
"""

from collections.abc import Iterable
from http import HTTPStatus

from app.domain.review.model.issue_id import (
    IssueId,
)
from app.domain.review.model.issues import (
    IssueLevel,
    ReviewIssue,
    SuggestedFix,
)
from app.domain.shared.errors import (
    ErrorCode,
    OpenScoreError,
)


class IssueNotOpenError(OpenScoreError):
    """The issue is not open: no check finds it on the current version, or it was decided."""

    error_code = ErrorCode.ISSUE_NOT_OPEN
    http_status = HTTPStatus.CONFLICT


class NoSuggestedFixError(OpenScoreError):
    """Accept was sent for an issue that has no suggested fix; only keep is possible."""

    error_code = ErrorCode.NO_SUGGESTED_FIX
    http_status = HTTPStatus.UNPROCESSABLE_ENTITY


class UsePageRetryError(OpenScoreError):
    """A decision was sent for a page issue; a page issue is answered by retrying the page."""

    error_code = ErrorCode.USE_PAGE_RETRY
    http_status = HTTPStatus.UNPROCESSABLE_ENTITY


def open_issue_with_id(*, open_issues: Iterable[ReviewIssue], issue_id: IssueId) -> ReviewIssue:
    """Return the open issue with `issue_id`.

    Args:
        open_issues: The issues without a decision, found on the version the user looked at.
        issue_id: The issue the user decided on.

    Raises:
        IssueNotOpenError: If no open issue has that id.
    """
    for issue in open_issues:
        if issue.issue_id == issue_id:
            return issue
    raise IssueNotOpenError(message="This issue is not open: it was decided or is gone.")


def require_not_a_page_issue(issue: ReviewIssue) -> None:
    """Raise `UsePageRetryError` for a page issue, which stores no decision."""
    if issue.level is IssueLevel.PAGE:
        raise UsePageRetryError(message="A page that could not be read is retried, not decided.")


def suggested_fix_to_accept(issue: ReviewIssue, *, fix_index: int = 0) -> SuggestedFix:
    """Return the offered fix the user chose, which accepting it applies.

    Raises:
        NoSuggestedFixError: If the issue offers no fix with that index.
    """
    offered_fixes = issue.offered_fixes()
    if not 0 <= fix_index < len(offered_fixes):
        raise NoSuggestedFixError(message="This issue has no such fix to accept.")
    return offered_fixes[fix_index]

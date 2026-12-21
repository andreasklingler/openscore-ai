"""Page issues: one for every page that is missing from the score because it could not be read.

The review service adds them after every check run. They offer only a page retry and store no
decision: if the page fails again, its issue simply shows up again.
"""

from app.domain.review.issue_id import issue_id_for_page
from app.domain.review.issues import IssueLevel, RetryPage, ReviewIssue

TRANSCRIPTION_FAILED_CHECK_NAME = "transcription_failed"


def transcription_failed_issue(page_number: int) -> ReviewIssue:
    """Return the issue for a page that could not be read, offering to read it again.

    Args:
        page_number: The missing page, counted from 1. It is also the finding key.

    Returns:
        A page issue with a `RetryPage` action.
    """
    issue_id = issue_id_for_page(
        check_name=TRANSCRIPTION_FAILED_CHECK_NAME,
        page_number=page_number,
        finding_key=str(page_number),
    )
    message = f"Page {page_number} is missing from the score: it could not be read yet."
    return ReviewIssue(
        issue_id=issue_id,
        check_name=TRANSCRIPTION_FAILED_CHECK_NAME,
        level=IssueLevel.PAGE,
        page_number=page_number,
        message=message,
        suggested_action=RetryPage(page_number=page_number),
    )


def transcription_failed_issues(missing_page_numbers: frozenset[int]) -> tuple[ReviewIssue, ...]:
    """Return one `transcription_failed` issue per missing page, in page order.

    Args:
        missing_page_numbers: The pages that are missing from the score.

    Returns:
        The page issues, lowest page first.
    """
    pages_in_order = sorted(missing_page_numbers)
    return tuple(transcription_failed_issue(page_number) for page_number in pages_in_order)

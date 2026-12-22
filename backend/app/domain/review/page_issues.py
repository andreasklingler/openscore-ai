"""Page issues: about a whole page, not about an element of the score.

A page that is missing because it could not be read gets one that offers a retry. A page with
staves whose part is only a guess gets one that asks the user to check the parts. The review
service adds them after every check run. They store no decision.
"""

from collections.abc import Iterable
from itertools import groupby

from app.domain.part_assignment import StaffPosition
from app.domain.review.issue_id import issue_id_for_page
from app.domain.review.issues import IssueLevel, RetryPage, ReviewIssue

TRANSCRIPTION_FAILED_CHECK_NAME = "transcription_failed"
GUESSED_PART_CHECK_NAME = "guessed_part"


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


def guessed_part_issues(guessed_positions: Iterable[StaffPosition]) -> tuple[ReviewIssue, ...]:
    """Return one issue per page with staves whose part is only a guess, in page order.

    Args:
        guessed_positions: The staves whose part is a guess, in any order.
    """
    positions = sorted(
        guessed_positions, key=lambda p: (p.page_number, p.system_number, p.staff_number)
    )
    return tuple(
        _guessed_part_issue(page_number=page_number, positions=tuple(positions_on_page))
        for page_number, positions_on_page in groupby(positions, key=lambda p: p.page_number)
    )


def _guessed_part_issue(*, page_number: int, positions: tuple[StaffPosition, ...]) -> ReviewIssue:
    """Name the doubtful staves of one page."""
    staff_texts = [f"system {p.system_number} staff {p.staff_number}" for p in positions]
    message = f"Check the parts on page {page_number}: a guess for {', '.join(staff_texts)}."
    issue_id = issue_id_for_page(
        check_name=GUESSED_PART_CHECK_NAME,
        page_number=page_number,
        finding_key=str(page_number),
    )
    return ReviewIssue(
        issue_id=issue_id,
        check_name=GUESSED_PART_CHECK_NAME,
        level=IssueLevel.PAGE,
        page_number=page_number,
        message=message,
    )

"""Issues about a whole page, added by the review service after every check run.

A page that is missing because it could not be read gets a page issue that offers a retry and
stores no decision. A page with staves whose part is only a guess gets an issue that asks the
user to check the parts; it is a score issue, so the user can keep it.
"""

from collections.abc import Iterable
from itertools import groupby

from app.domain.parts.part_assignment import (
    StaffPosition,
    SurveyNotice,
)
from app.domain.review.model.issue_id import (
    issue_id_for_page,
    issue_id_for_score,
)
from app.domain.review.model.issues import (
    IssueLevel,
    RetryPage,
    ReviewIssue,
)

TRANSCRIPTION_FAILED_CHECK_NAME = "transcription_failed"
GUESSED_PART_CHECK_NAME = "guessed_part"
SURVEY_NOT_USED_CHECK_NAME = "survey_not_used"

SURVEY_NOTICE_MESSAGES = {
    SurveyNotice.NO_SURVEY: (
        "The first look at the sheet failed, so title, composer and part names come from the "
        "reading alone. Check them."
    ),
    SurveyNotice.STAFF_COUNT_DIFFERS: (
        "The first look at the sheet found another number of staves than the reading, so its "
        "part names are not used. Check the parts."
    ),
    SurveyNotice.CHOICE_STAFF_COUNT_DIFFERS: (
        "The reading found another number of staves than you confirmed, so your part names and "
        "skipped staves are not used. Check the parts."
    ),
}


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


def survey_issues(survey_notice: SurveyNotice | None) -> tuple[ReviewIssue, ...]:
    """Return the score issue that says why the sheet survey was not used, if it wasn't."""
    if survey_notice is None:
        return ()
    issue_id = issue_id_for_score(
        check_name=SURVEY_NOT_USED_CHECK_NAME, finding_key=survey_notice.value
    )
    return (
        ReviewIssue(
            issue_id=issue_id,
            check_name=SURVEY_NOT_USED_CHECK_NAME,
            level=IssueLevel.SCORE,
            message=SURVEY_NOTICE_MESSAGES[survey_notice],
        ),
    )


def _guessed_part_issue(*, page_number: int, positions: tuple[StaffPosition, ...]) -> ReviewIssue:
    """Name the doubtful staves of one page."""
    staff_texts = [f"system {p.system_number} staff {p.staff_number}" for p in positions]
    message = f"Check the parts on page {page_number}: a guess for {', '.join(staff_texts)}."
    issue_id = issue_id_for_score(check_name=GUESSED_PART_CHECK_NAME, finding_key=str(page_number))
    return ReviewIssue(
        issue_id=issue_id,
        check_name=GUESSED_PART_CHECK_NAME,
        level=IssueLevel.SCORE,
        page_number=page_number,
        message=message,
    )

from app.domain.parts.model.part_assignment import StaffPosition
from app.domain.review.corrections.automatic.page_issues import (
    guessed_part_issues,
    transcription_failed_issue,
)
from app.domain.review.model.issues.review_issue import IssueLevel, RetryPage


def test_a_failed_page_gives_a_page_issue_offering_a_retry() -> None:
    issue = transcription_failed_issue(3)

    assert issue.issue_id == "transcription_failed:page 3:3"
    assert issue.level is IssueLevel.PAGE
    assert issue.page_number == 3
    assert issue.suggested_action == RetryPage(page_number=3)


def test_staves_with_a_guessed_part_give_one_issue_per_page() -> None:
    positions = (
        StaffPosition(page_number=2, system_number=1, staff_number=1),
        StaffPosition(page_number=1, system_number=2, staff_number=2),
        StaffPosition(page_number=1, system_number=1, staff_number=1),
    )

    issues = guessed_part_issues(positions)

    assert [(issue.page_number, issue.suggested_action) for issue in issues] == [
        (1, None),
        (2, None),
    ]
    assert issues[0].message == (
        "Check the parts on page 1: a guess for system 1 staff 1, system 2 staff 2."
    )

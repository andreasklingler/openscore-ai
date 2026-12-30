import pytest

from app.domain.review.handling.deciding import (
    IssueNotOpenError,
    NoSuggestedFixError,
    UsePageRetryError,
    open_issue_with_id,
    require_not_a_page_issue,
    suggested_fix_to_accept,
)
from app.domain.review.model.edits.note_edit_types import RemoveTie
from app.domain.review.model.issues.issue_id import IssueId, issue_id_for_element, issue_id_for_page
from app.domain.review.model.issues.review_issue import (
    IssueLevel,
    RetryPage,
    ReviewIssue,
    SuggestedFix,
)
from app.domain.score.basics.element_id import ElementId

TIED_NOTE_ID = ElementId("P1-pg1-m1-v1-e1")
REMOVE_TIE_FIX = SuggestedFix(
    description="Remove the tie", edits=(RemoveTie(element_id=TIED_NOTE_ID),)
)
TIE_ISSUE = ReviewIssue(
    issue_id=issue_id_for_element(
        check_name="tie_target", target_id=TIED_NOTE_ID, finding_key="tie"
    ),
    check_name="tie_target",
    level=IssueLevel.ELEMENT,
    target_id=TIED_NOTE_ID,
    message="The tie leads to a rest.",
    suggested_action=REMOVE_TIE_FIX,
)
LOW_CONFIDENCE_ISSUE = ReviewIssue(
    issue_id=issue_id_for_element(
        check_name="low_confidence", target_id=TIED_NOTE_ID, finding_key="confidence"
    ),
    check_name="low_confidence",
    level=IssueLevel.ELEMENT,
    target_id=TIED_NOTE_ID,
    message="This note is hard to read.",
)
FAILED_PAGE_ISSUE = ReviewIssue(
    issue_id=issue_id_for_page(check_name="transcription_failed", page_number=2, finding_key="2"),
    check_name="transcription_failed",
    level=IssueLevel.PAGE,
    page_number=2,
    message="Page 2 could not be read.",
    suggested_action=RetryPage(page_number=2),
)


def test_open_issue_is_found_by_its_id() -> None:
    open_issues = (LOW_CONFIDENCE_ISSUE, TIE_ISSUE)

    issue = open_issue_with_id(open_issues=open_issues, issue_id=TIE_ISSUE.issue_id)

    assert issue == TIE_ISSUE


def test_issue_that_is_not_open_is_refused() -> None:
    unknown_issue_id = IssueId("tie_target:P1-pg1-m1-v1-e9:tie")

    with pytest.raises(IssueNotOpenError):
        open_issue_with_id(open_issues=(TIE_ISSUE,), issue_id=unknown_issue_id)


def test_page_issue_is_answered_by_a_page_retry() -> None:
    with pytest.raises(UsePageRetryError):
        require_not_a_page_issue(FAILED_PAGE_ISSUE)


def test_element_issue_passes_the_page_issue_check() -> None:
    require_not_a_page_issue(TIE_ISSUE)


def test_accepting_takes_the_issues_own_fix() -> None:
    assert suggested_fix_to_accept(TIE_ISSUE) == REMOVE_TIE_FIX


def test_accepting_an_issue_without_a_fix_is_refused() -> None:
    with pytest.raises(NoSuggestedFixError):
        suggested_fix_to_accept(LOW_CONFIDENCE_ISSUE)

import pytest

from app.domain.review.model.issues.issue_id import issue_id_for_element, issue_id_for_page
from app.domain.review.model.issues.review_issue import (
    IssueLevel,
    ReviewIssue,
    SuggestedFix,
    count_coloured_notes,
)
from app.domain.score.basics.element_id import ElementId
from app.domain.shared.validation import InvalidDomainValueError

TIED_NOTE_ID = ElementId("P1-pg1-m1-v1-e1")
TIE_ISSUE_ID = issue_id_for_element(
    check_name="tie_target", target_id=TIED_NOTE_ID, finding_key="tie"
)
PAGE_ISSUE_ID = issue_id_for_page(check_name="transcription_failed", page_number=2, finding_key="2")


@pytest.mark.parametrize("level", [IssueLevel.ELEMENT, IssueLevel.MEASURE, IssueLevel.PART])
def test_issue_about_an_element_rejects_missing_target(level: IssueLevel) -> None:
    with pytest.raises(InvalidDomainValueError, match="needs a target id"):
        ReviewIssue(
            issue_id=TIE_ISSUE_ID,
            check_name="tie_target",
            level=level,
            message="The tie leads to a rest.",
        )


def test_page_issue_rejects_target() -> None:
    with pytest.raises(InvalidDomainValueError, match="has no target id"):
        ReviewIssue(
            issue_id=PAGE_ISSUE_ID,
            check_name="transcription_failed",
            level=IssueLevel.PAGE,
            target_id=TIED_NOTE_ID,
            page_number=2,
            message="Page 2 could not be read.",
        )


def test_suggested_fix_rejects_no_edits() -> None:
    with pytest.raises(InvalidDomainValueError, match="edits"):
        SuggestedFix(description="Do nothing", edits=())


def test_issue_rejects_id_built_for_another_element() -> None:
    other_note_id = issue_id_for_element(
        check_name="tie_target", target_id=ElementId("P1-pg1-m1-v1-e2"), finding_key="tie"
    )

    with pytest.raises(InvalidDomainValueError, match="issue id must start with"):
        ReviewIssue(
            issue_id=other_note_id,
            check_name="tie_target",
            level=IssueLevel.ELEMENT,
            target_id=TIED_NOTE_ID,
            message="The tie leads to a rest.",
        )


def test_a_note_with_two_issues_counts_as_one_coloured_note() -> None:
    tie_issue = ReviewIssue(
        issue_id=TIE_ISSUE_ID,
        check_name="tie_target",
        level=IssueLevel.ELEMENT,
        target_id=TIED_NOTE_ID,
        message="The tie leads to a rest.",
    )
    range_issue = ReviewIssue(
        issue_id=issue_id_for_element(
            check_name="voice_range", target_id=TIED_NOTE_ID, finding_key="range"
        ),
        check_name="voice_range",
        level=IssueLevel.ELEMENT,
        target_id=TIED_NOTE_ID,
        message="The note is out of the voice's range.",
    )

    assert count_coloured_notes((tie_issue, range_issue)) == 1

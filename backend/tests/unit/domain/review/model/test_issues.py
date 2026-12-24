from fractions import Fraction

import pytest

from app.domain.review.model.edits import (
    RemoveTie,
)
from app.domain.review.model.issue_id import (
    IssueId,
    issue_id_for_element,
    issue_id_for_page,
    issue_id_for_score,
)
from app.domain.review.model.issues import (
    IssueLevel,
    RetryPage,
    ReviewIssue,
    SuggestedFix,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.score_position import (
    ScorePosition,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)

TIED_NOTE_ID = ElementId("P1-pg1-m1-v1-e1")
TIE_ISSUE_ID = issue_id_for_element(
    check_name="tie_target", target_id=TIED_NOTE_ID, finding_key="tie"
)
PAGE_ISSUE_ID = issue_id_for_page(check_name="transcription_failed", page_number=2, finding_key="2")
SCORE_ISSUE_ID = issue_id_for_score(check_name="part_lengths", finding_key="measures")
REMOVE_TIE_FIX = SuggestedFix(
    description="Remove the tie", edits=(RemoveTie(element_id=TIED_NOTE_ID),)
)


def test_element_issue_keeps_where_to_show_it_and_its_fix() -> None:
    position = ScorePosition(measure_index=0, offset=Fraction(1, 4))

    issue = ReviewIssue(
        issue_id=TIE_ISSUE_ID,
        check_name="tie_target",
        level=IssueLevel.ELEMENT,
        target_id=TIED_NOTE_ID,
        page_number=1,
        position=position,
        message="The tie leads to a rest.",
        suggested_action=REMOVE_TIE_FIX,
    )

    assert (issue.page_number, issue.position, issue.suggested_action) == (
        1,
        position,
        REMOVE_TIE_FIX,
    )


def test_page_issue_offers_a_page_retry() -> None:
    issue = ReviewIssue(
        issue_id=PAGE_ISSUE_ID,
        check_name="transcription_failed",
        level=IssueLevel.PAGE,
        page_number=2,
        message="Page 2 could not be read.",
        suggested_action=RetryPage(page_number=2),
    )

    assert issue.suggested_action == RetryPage(page_number=2)


def test_score_issue_needs_no_target_or_page() -> None:
    issue = ReviewIssue(
        issue_id=SCORE_ISSUE_ID,
        check_name="part_lengths",
        level=IssueLevel.SCORE,
        message="The parts have different lengths.",
    )

    assert (issue.target_id, issue.page_number, issue.suggested_action) == (None, None, None)


def test_issue_rejects_id_of_another_check() -> None:
    with pytest.raises(InvalidDomainValueError, match="issue id must start with"):
        ReviewIssue(
            issue_id=TIE_ISSUE_ID,
            check_name="low_confidence",
            level=IssueLevel.ELEMENT,
            target_id=TIED_NOTE_ID,
            message="Hard to read.",
        )


def test_issue_rejects_id_whose_check_name_only_starts_alike() -> None:
    with pytest.raises(InvalidDomainValueError, match="issue id must start with"):
        ReviewIssue(
            issue_id=IssueId("tie_target_extra:P1:tie"),
            check_name="tie_target",
            level=IssueLevel.PART,
            target_id=ElementId("P1"),
            message="Something about the part.",
        )


def test_issue_rejects_empty_message() -> None:
    with pytest.raises(InvalidDomainValueError, match="message"):
        ReviewIssue(
            issue_id=SCORE_ISSUE_ID,
            check_name="part_lengths",
            level=IssueLevel.SCORE,
            message="",
        )


def test_issue_rejects_page_zero() -> None:
    with pytest.raises(InvalidDomainValueError, match="page_number"):
        ReviewIssue(
            issue_id=TIE_ISSUE_ID,
            check_name="tie_target",
            level=IssueLevel.ELEMENT,
            target_id=TIED_NOTE_ID,
            page_number=0,
            message="The tie leads to a rest.",
        )


def test_issue_rejects_malformed_target_id() -> None:
    with pytest.raises(InvalidDomainValueError, match="element id"):
        ReviewIssue(
            issue_id=TIE_ISSUE_ID,
            check_name="tie_target",
            level=IssueLevel.ELEMENT,
            target_id=ElementId("P1 m1"),
            message="The tie leads to a rest.",
        )


@pytest.mark.parametrize("level", [IssueLevel.ELEMENT, IssueLevel.MEASURE, IssueLevel.PART])
def test_issue_about_an_element_rejects_missing_target(level: IssueLevel) -> None:
    with pytest.raises(InvalidDomainValueError, match="needs a target id"):
        ReviewIssue(
            issue_id=TIE_ISSUE_ID,
            check_name="tie_target",
            level=level,
            message="The tie leads to a rest.",
        )


@pytest.mark.parametrize("level", [IssueLevel.ELEMENT, IssueLevel.MEASURE, IssueLevel.PART])
def test_issue_about_an_element_rejects_page_retry(level: IssueLevel) -> None:
    with pytest.raises(InvalidDomainValueError, match="only page issues"):
        ReviewIssue(
            issue_id=TIE_ISSUE_ID,
            check_name="tie_target",
            level=level,
            target_id=TIED_NOTE_ID,
            message="The tie leads to a rest.",
            suggested_action=RetryPage(page_number=1),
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


def test_page_issue_rejects_missing_page_number() -> None:
    with pytest.raises(InvalidDomainValueError, match="needs a page number"):
        ReviewIssue(
            issue_id=PAGE_ISSUE_ID,
            check_name="transcription_failed",
            level=IssueLevel.PAGE,
            message="Page 2 could not be read.",
        )


def test_page_issue_rejects_suggested_fix() -> None:
    with pytest.raises(InvalidDomainValueError, match="only offer a page retry"):
        ReviewIssue(
            issue_id=PAGE_ISSUE_ID,
            check_name="transcription_failed",
            level=IssueLevel.PAGE,
            page_number=2,
            message="Page 2 could not be read.",
            suggested_action=REMOVE_TIE_FIX,
        )


def test_score_issue_rejects_target() -> None:
    with pytest.raises(InvalidDomainValueError, match="has no target id"):
        ReviewIssue(
            issue_id=SCORE_ISSUE_ID,
            check_name="part_lengths",
            level=IssueLevel.SCORE,
            target_id=ElementId("P1"),
            message="The parts have different lengths.",
        )


def test_score_issue_rejects_page_retry() -> None:
    with pytest.raises(InvalidDomainValueError, match="only page issues"):
        ReviewIssue(
            issue_id=SCORE_ISSUE_ID,
            check_name="part_lengths",
            level=IssueLevel.SCORE,
            message="The parts have different lengths.",
            suggested_action=RetryPage(page_number=1),
        )


def test_suggested_fix_rejects_no_edits() -> None:
    with pytest.raises(InvalidDomainValueError, match="edits"):
        SuggestedFix(description="Do nothing", edits=())


def test_suggested_fix_rejects_empty_description() -> None:
    with pytest.raises(InvalidDomainValueError, match="description"):
        SuggestedFix(description="", edits=(RemoveTie(element_id=TIED_NOTE_ID),))


def test_retry_page_rejects_page_zero() -> None:
    with pytest.raises(InvalidDomainValueError, match="page_number"):
        RetryPage(page_number=0)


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


def test_page_issue_rejects_id_built_for_another_page() -> None:
    with pytest.raises(InvalidDomainValueError, match="issue id must start with"):
        ReviewIssue(
            issue_id=PAGE_ISSUE_ID,
            check_name="transcription_failed",
            level=IssueLevel.PAGE,
            page_number=3,
            message="Page 3 could not be read.",
        )


def test_element_issue_rejects_score_issue_id() -> None:
    with pytest.raises(InvalidDomainValueError, match="issue id must start with"):
        ReviewIssue(
            issue_id=SCORE_ISSUE_ID,
            check_name="part_lengths",
            level=IssueLevel.PART,
            target_id=ElementId("P1"),
            message="The part is shorter than the others.",
        )


def test_issue_rejects_id_without_finding_key() -> None:
    with pytest.raises(InvalidDomainValueError, match="finding key"):
        ReviewIssue(
            issue_id=IssueId("part_lengths:whole score:"),
            check_name="part_lengths",
            level=IssueLevel.SCORE,
            message="The parts have different lengths.",
        )


def test_issue_rejects_check_name_not_in_lower_snake_case() -> None:
    with pytest.raises(InvalidDomainValueError, match="check name"):
        ReviewIssue(
            issue_id=IssueId("PartLengths:whole score:measures"),
            check_name="PartLengths",
            level=IssueLevel.SCORE,
            message="The parts have different lengths.",
        )

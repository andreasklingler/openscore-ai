from fractions import Fraction

from app.domain.review.corrections.page_issues import (
    transcription_failed_issue,
)
from app.domain.review.model.issue_id import (
    issue_id_for_element,
    issue_id_for_score,
)
from app.domain.review.model.issue_order import (
    open_issues_in_review_order,
)
from app.domain.review.model.issues import (
    IssueLevel,
    ReviewIssue,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.score_position import (
    ScorePosition,
)


def element_issue(*, target_id: str, page_number: int | None, measure_index: int) -> ReviewIssue:
    element_id = element_id_from_text(target_id)
    issue_id = issue_id_for_element(
        check_name="low_confidence", target_id=element_id, finding_key="confidence"
    )
    position = ScorePosition(measure_index=measure_index, offset=Fraction(1, 4))
    return ReviewIssue(
        issue_id=issue_id,
        check_name="low_confidence",
        level=IssueLevel.ELEMENT,
        target_id=element_id,
        page_number=page_number,
        position=position,
        message="Hard to read.",
    )


def score_issue(finding_key: str) -> ReviewIssue:
    issue_id = issue_id_for_score(check_name="part_lengths", finding_key=finding_key)
    return ReviewIssue(
        issue_id=issue_id,
        check_name="part_lengths",
        level=IssueLevel.SCORE,
        message="The parts have different lengths.",
    )


def test_page_issues_come_first_then_score_positions_then_score_issues() -> None:
    page_issue = transcription_failed_issue(4)
    note_issue = element_issue(target_id="P1-pg1-m1-v1-e1", page_number=1, measure_index=0)
    whole_score_issue = score_issue("measures")

    ordered = open_issues_in_review_order(
        issues=[whole_score_issue, note_issue, page_issue], decided_issue_ids=frozenset()
    )

    assert ordered == (page_issue, note_issue, whole_score_issue)


def test_issues_in_the_score_are_ordered_by_page_then_position() -> None:
    later_page = element_issue(target_id="P1-pg2-m1-v1-e1", page_number=2, measure_index=1)
    later_measure = element_issue(target_id="P1-pg1-m2-v1-e1", page_number=1, measure_index=1)
    earlier_measure = element_issue(target_id="P1-pg1-m1-v1-e1", page_number=1, measure_index=0)

    ordered = open_issues_in_review_order(
        issues=[later_page, later_measure, earlier_measure], decided_issue_ids=frozenset()
    )

    assert ordered == (earlier_measure, later_measure, later_page)


def test_an_issue_without_a_page_comes_after_those_with_one() -> None:
    without_page = element_issue(target_id="P1-pg1-m1-v1-e1", page_number=None, measure_index=0)
    with_page = element_issue(target_id="P1-pg3-m1-v1-e1", page_number=3, measure_index=5)

    ordered = open_issues_in_review_order(
        issues=[without_page, with_page], decided_issue_ids=frozenset()
    )

    assert ordered == (with_page, without_page)


def test_an_issue_without_a_position_comes_after_those_with_one_on_its_page() -> None:
    measure_id = element_id_from_text("P1-pg1-m9")
    issue_id = issue_id_for_element(
        check_name="page_break_signatures", target_id=measure_id, finding_key="key"
    )
    without_position = ReviewIssue(
        issue_id=issue_id,
        check_name="page_break_signatures",
        level=IssueLevel.PART,
        target_id=measure_id,
        page_number=1,
        message="The key changes at the page break.",
    )
    with_position = element_issue(target_id="P1-pg1-m9-v1-e1", page_number=1, measure_index=8)

    ordered = open_issues_in_review_order(
        issues=[without_position, with_position], decided_issue_ids=frozenset()
    )

    assert ordered == (with_position, without_position)


def test_issues_at_the_same_place_are_ordered_by_issue_id() -> None:
    second = score_issue("voices")
    first = score_issue("measures")

    ordered = open_issues_in_review_order(issues=[second, first], decided_issue_ids=frozenset())

    assert ordered == (first, second)


def test_decided_issues_are_hidden() -> None:
    decided = score_issue("measures")
    still_open = score_issue("voices")

    ordered = open_issues_in_review_order(
        issues=[decided, still_open], decided_issue_ids=frozenset({decided.issue_id})
    )

    assert ordered == (still_open,)

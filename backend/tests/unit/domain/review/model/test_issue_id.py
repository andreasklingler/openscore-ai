from app.domain.review.model.issues.issue_id import (
    IssueId,
    issue_id_for_element,
    issue_id_for_page,
    parts_of_issue_id,
)
from app.domain.score.basics.element_id import ElementId


def test_element_issue_id_joins_check_name_target_and_finding_key() -> None:
    issue_id = issue_id_for_element(
        check_name="tie_target", target_id=ElementId("P1-pg1-m2-v1-e3"), finding_key="tie"
    )

    assert issue_id == "tie_target:P1-pg1-m2-v1-e3:tie"


def test_same_finding_on_same_element_gets_same_issue_id() -> None:
    first_issue_id = issue_id_for_element(
        check_name="low_confidence", target_id=ElementId("P1-pg1-m1"), finding_key="confidence"
    )
    second_issue_id = issue_id_for_element(
        check_name="low_confidence", target_id=ElementId("P1-pg1-m1"), finding_key="confidence"
    )

    assert first_issue_id == second_issue_id


def test_page_issue_id_names_the_page() -> None:
    issue_id = issue_id_for_page(check_name="transcription_failed", page_number=3, finding_key="3")

    assert issue_id == "transcription_failed:page 3:3"


def test_an_issue_id_is_taken_apart_again() -> None:
    issue_id = IssueId("measure_duration:P1-pg1-m2:1")

    parts = parts_of_issue_id(issue_id)

    assert (parts.check_name, parts.subject, parts.finding_key) == (
        "measure_duration",
        "P1-pg1-m2",
        "1",
    )

import pytest

from app.domain.review.model.issue_id import (
    IssueId,
    is_issue_of_check,
    issue_id_for_element,
    issue_id_for_page,
    issue_id_for_score,
    parts_of_issue_id,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)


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


def test_score_issue_id_uses_a_subject_no_element_id_can_have() -> None:
    score_issue_id = issue_id_for_score(check_name="part_lengths", finding_key="measures")
    element_issue_id = issue_id_for_element(
        check_name="part_lengths", target_id=ElementId("score"), finding_key="measures"
    )

    assert score_issue_id == "part_lengths:whole score:measures"
    assert score_issue_id != element_issue_id


def test_page_issue_id_rejects_page_zero() -> None:
    with pytest.raises(InvalidDomainValueError, match="page_number"):
        issue_id_for_page(check_name="transcription_failed", page_number=0, finding_key="0")


def test_element_issue_id_rejects_malformed_target_id() -> None:
    with pytest.raises(InvalidDomainValueError, match="element id"):
        issue_id_for_element(
            check_name="tie_target", target_id=ElementId("P1:m1"), finding_key="tie"
        )


@pytest.mark.parametrize("check_name", ["", "TieTarget", "tie-target", "1_check", "tie:target"])
def test_issue_id_rejects_check_name_not_in_lower_snake_case(check_name: str) -> None:
    with pytest.raises(InvalidDomainValueError, match="check name"):
        issue_id_for_score(check_name=check_name, finding_key="key")


@pytest.mark.parametrize("finding_key", ["", "voice:1"])
def test_issue_id_rejects_empty_finding_key_or_one_with_separator(finding_key: str) -> None:
    with pytest.raises(InvalidDomainValueError, match="finding key"):
        issue_id_for_score(check_name="measure_duration", finding_key=finding_key)


def test_an_issue_id_is_taken_apart_again() -> None:
    issue_id = IssueId("measure_duration:P1-pg1-m2:1")

    parts = parts_of_issue_id(issue_id)

    assert (parts.check_name, parts.subject, parts.finding_key) == (
        "measure_duration",
        "P1-pg1-m2",
        "1",
    )


def test_an_issue_belongs_to_the_check_named_in_full() -> None:
    issue_id = IssueId("measure_duration:P1-pg1-m2:1")

    assert is_issue_of_check(issue_id=issue_id, check_name="measure_duration")
    assert not is_issue_of_check(issue_id=issue_id, check_name="measure")


def test_an_issue_id_with_too_few_parts_is_not_taken_apart() -> None:
    with pytest.raises(InvalidDomainValueError, match="3 parts"):
        parts_of_issue_id(IssueId("tie_target:gone"))

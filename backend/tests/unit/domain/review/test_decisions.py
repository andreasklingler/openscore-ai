from app.domain.review.decisions import DecisionKind, ReviewDecision
from app.domain.review.issue_id import issue_id_for_page


def test_decision_kinds_serialise_as_lowercase_words() -> None:
    assert [kind.value for kind in DecisionKind] == ["accept", "keep"]


def test_decision_names_its_issue_and_kind() -> None:
    issue_id = issue_id_for_page(check_name="transcription_failed", page_number=1, finding_key="1")

    decision = ReviewDecision(issue_id=issue_id, kind=DecisionKind.KEEP)

    assert (decision.issue_id, decision.kind) == (issue_id, DecisionKind.KEEP)

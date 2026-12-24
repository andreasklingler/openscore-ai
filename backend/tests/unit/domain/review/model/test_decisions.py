from app.domain.review.model.decisions import (
    DecisionKind,
    ReviewDecision,
)
from app.domain.review.model.issue_id import (
    issue_id_for_element,
)
from app.domain.score.basics.element_id import (
    ElementId,
)


def test_decision_kinds_serialise_as_lowercase_words() -> None:
    assert [kind.value for kind in DecisionKind] == ["accept", "keep"]


def test_decision_names_its_issue_and_kind() -> None:
    issue_id = issue_id_for_element(
        check_name="tie_target", target_id=ElementId("P1-pg1-m1-v1-e1"), finding_key="tie"
    )

    decision = ReviewDecision(issue_id=issue_id, kind=DecisionKind.KEEP)

    assert (decision.issue_id, decision.kind) == (issue_id, DecisionKind.KEEP)

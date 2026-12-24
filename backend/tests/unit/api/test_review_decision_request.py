from uuid import UUID

from app.api.review import (
    ReviewDecisionRequest,
    issue_decision_from_request,
)
from app.domain.jobs.job import (
    JobId,
)
from app.domain.jobs.score_versions import (
    ScoreVersion,
)
from app.domain.review.model.decisions import (
    DecisionKind,
    ReviewDecision,
)
from app.domain.review.model.issue_id import (
    IssueId,
)
from app.services.review.review_service import (
    IssueDecision,
)

JOB_ID = JobId(UUID("00000000-0000-4000-8000-000000000001"))
TIE_ISSUE_ID = "tie_target:P1-pg1-m1-v1-e1:tie"


def test_issue_decision_from_request_keeps_the_issue_kind_and_seen_version() -> None:
    decision_request = ReviewDecisionRequest(
        issue_id=TIE_ISSUE_ID, kind=DecisionKind.ACCEPT, score_version=3
    )

    issue_decision = issue_decision_from_request(job_id=JOB_ID, decision_request=decision_request)

    assert issue_decision == IssueDecision(
        job_id=JOB_ID,
        decision=ReviewDecision(issue_id=IssueId(TIE_ISSUE_ID), kind=DecisionKind.ACCEPT),
        seen_score_version=ScoreVersion(3),
    )

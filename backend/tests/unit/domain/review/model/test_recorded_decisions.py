from uuid import UUID

import pytest

from app.domain.jobs.job import (
    JobId,
)
from app.domain.jobs.score_versions import (
    ScoreVersion,
)
from app.domain.review.model.decisions import (
    DecisionKind,
)
from app.domain.review.model.edits import (
    RemoveTie,
)
from app.domain.review.model.issue_id import (
    IssueId,
)
from app.domain.review.model.recorded_decisions import (
    RecordedDecision,
    decided_issue_ids,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)

JOB_ID = JobId(UUID("00000000-0000-4000-8000-000000000001"))
TIE_ISSUE_ID = IssueId("tie_target:P1-pg1-m1-v1-e1:tie")
REST_ISSUE_ID = IssueId("low_confidence:P1-pg1-m1-v1-e2:confidence")
REMOVE_TIE = RemoveTie(element_id=ElementId("P1-pg1-m1-v1-e1"))


def accept_on_version_one(*, produced_score_version: ScoreVersion) -> RecordedDecision:
    return RecordedDecision(
        job_id=JOB_ID,
        issue_id=TIE_ISSUE_ID,
        kind=DecisionKind.ACCEPT,
        seen_score_version=ScoreVersion(1),
        produced_score_version=produced_score_version,
        accepted_edits=(REMOVE_TIE,),
    )


def keep_of_rest_issue() -> RecordedDecision:
    return RecordedDecision(
        job_id=JOB_ID,
        issue_id=REST_ISSUE_ID,
        kind=DecisionKind.KEEP,
        seen_score_version=ScoreVersion(1),
        produced_score_version=None,
        accepted_edits=(),
    )


def test_accept_produces_the_version_after_the_seen_one() -> None:
    decision = accept_on_version_one(produced_score_version=ScoreVersion(2))

    assert decision.accepted_edits == (REMOVE_TIE,)


def test_accept_producing_another_version_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="produces version 2"):
        accept_on_version_one(produced_score_version=ScoreVersion(3))


def test_accept_without_edits_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="edits"):
        RecordedDecision(
            job_id=JOB_ID,
            issue_id=TIE_ISSUE_ID,
            kind=DecisionKind.ACCEPT,
            seen_score_version=ScoreVersion(1),
            produced_score_version=ScoreVersion(2),
            accepted_edits=(),
        )


def test_keep_with_edits_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="changes nothing"):
        RecordedDecision(
            job_id=JOB_ID,
            issue_id=TIE_ISSUE_ID,
            kind=DecisionKind.KEEP,
            seen_score_version=ScoreVersion(1),
            produced_score_version=None,
            accepted_edits=(REMOVE_TIE,),
        )


def test_decided_issue_ids_name_every_decided_issue() -> None:
    decisions = (
        accept_on_version_one(produced_score_version=ScoreVersion(2)),
        keep_of_rest_issue(),
    )

    assert decided_issue_ids(decisions) == {TIE_ISSUE_ID, REST_ISSUE_ID}

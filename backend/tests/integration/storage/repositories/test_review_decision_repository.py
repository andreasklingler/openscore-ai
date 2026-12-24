import pytest
from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    JobId,
)
from app.domain.jobs.score_versions import (
    ScoreVersion,
    ScoreVersionConflictError,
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
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.storage.repositories.job_repository import (
    JobRepository,
    NewJob,
)
from app.storage.repositories.review_decision_repository import (
    ReviewDecisionRepository,
)

NEW_JOB = NewJob(upload_file_name="etude.pdf", pdf_sha256="a" * 64)
TIE_ISSUE_ID = IssueId("tie_target:P1-pg1-m1-v1-e1:tie")
REST_ISSUE_ID = IssueId("low_confidence:P1-pg1-m1-v1-e2:confidence")


@pytest.fixture
def job_id(session: Session) -> JobId:
    job = JobRepository(session=session).create_job(NEW_JOB)
    return job.id


@pytest.fixture
def repository(session: Session) -> ReviewDecisionRepository:
    return ReviewDecisionRepository(session=session)


def accept_of_tie_issue(job_id: JobId) -> RecordedDecision:
    return RecordedDecision(
        job_id=job_id,
        issue_id=TIE_ISSUE_ID,
        kind=DecisionKind.ACCEPT,
        seen_score_version=ScoreVersion(1),
        produced_score_version=ScoreVersion(2),
        accepted_edits=(RemoveTie(element_id=ElementId("P1-pg1-m1-v1-e1")),),
    )


def keep_of_rest_issue(job_id: JobId) -> RecordedDecision:
    return RecordedDecision(
        job_id=job_id,
        issue_id=REST_ISSUE_ID,
        kind=DecisionKind.KEEP,
        seen_score_version=ScoreVersion(2),
        produced_score_version=None,
        accepted_edits=(),
    )


def test_a_job_without_decisions_lists_none(
    repository: ReviewDecisionRepository, job_id: JobId
) -> None:
    assert repository.list_decisions(job_id) == ()


def test_decisions_are_listed_in_the_order_they_were_made_with_their_edits(
    repository: ReviewDecisionRepository, job_id: JobId
) -> None:
    accept = accept_of_tie_issue(job_id)
    keep = keep_of_rest_issue(job_id)
    repository.save_decision(accept)
    repository.save_decision(keep)

    decisions = repository.list_decisions(job_id)

    assert decisions == (accept, keep)


def test_a_second_decision_on_the_same_issue_is_a_conflict(
    repository: ReviewDecisionRepository, job_id: JobId
) -> None:
    repository.save_decision(accept_of_tie_issue(job_id))

    with pytest.raises(ScoreVersionConflictError):
        repository.save_decision(accept_of_tie_issue(job_id))


def test_deleting_a_decision_keeps_the_others_in_order(
    repository: ReviewDecisionRepository, job_id: JobId
) -> None:
    accept = accept_of_tie_issue(job_id)
    keep = keep_of_rest_issue(job_id)
    repository.save_decision(accept)
    repository.save_decision(keep)

    repository.delete_decision(job_id=job_id, issue_id=TIE_ISSUE_ID)

    assert repository.list_decisions(job_id) == (keep,)


def test_a_deleted_issue_can_be_decided_again(
    repository: ReviewDecisionRepository, job_id: JobId
) -> None:
    repository.save_decision(accept_of_tie_issue(job_id))
    repository.save_decision(keep_of_rest_issue(job_id))
    repository.delete_decision(job_id=job_id, issue_id=TIE_ISSUE_ID)

    repository.save_decision(accept_of_tie_issue(job_id))

    issue_ids = [decision.issue_id for decision in repository.list_decisions(job_id)]
    assert issue_ids == [REST_ISSUE_ID, TIE_ISSUE_ID]


def test_deleting_a_decision_that_does_not_exist_is_a_bug(
    repository: ReviewDecisionRepository, job_id: JobId
) -> None:
    with pytest.raises(ValueError, match="no decision"):
        repository.delete_decision(job_id=job_id, issue_id=TIE_ISSUE_ID)

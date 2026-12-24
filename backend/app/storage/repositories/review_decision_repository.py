"""Save and list the review decisions of a job in the `review_decisions` table.

The repository flushes but never commits, so the review service saves an accepted decision
together with the score version it produced, in one transaction.
"""

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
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
from app.domain.review.model.issue_id import (
    IssueId,
)
from app.domain.review.model.recorded_decisions import (
    RecordedDecision,
)
from app.storage.engine.tables import (
    ReviewDecisionRow,
)
from app.storage.formats.stored_score_edit import (
    edits_from_stored_accepted_edits,
    stored_accepted_edits_from_edits,
    stored_accepted_edits_from_json,
)

FIRST_DECISION_NUMBER = 1


class ReviewDecisionRepository:
    """Saves and lists review decisions. Flushes, but never commits: the caller does.

    When a save raises `ScoreVersionConflictError`, the caller must roll back the session,
    because the failed insert may have ended its transaction.
    """

    def __init__(self, *, session: Session) -> None:
        """Use `session` for every query."""
        self._session = session

    def save_decision(self, decision: RecordedDecision) -> None:
        """Save `decision` as the job's next decision.

        Raises:
            ScoreVersionConflictError: If another save took the same decision number or decided
                the same issue first: the user decided on a review that has changed since.
        """
        row = ReviewDecisionRow(
            job_id=decision.job_id,
            decision_number=self._next_decision_number(decision.job_id),
            issue_id=decision.issue_id,
            kind=decision.kind,
            seen_score_version=decision.seen_score_version,
            produced_score_version=decision.produced_score_version,
            accepted_edits_json=_accepted_edits_json(decision),
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as error:
            message = "Another decision on this review was saved first."
            raise ScoreVersionConflictError(message=message) from error

    def list_decisions(self, job_id: JobId) -> tuple[RecordedDecision, ...]:
        """Return the job's decisions in the order they were made.

        Raises:
            UnsupportedScoreFormatError: If stored edits JSON has another format version.
            pydantic.ValidationError: If stored edits JSON does not match `StoredAcceptedEdits`.
            InvalidDomainValueError: If a stored row breaks an invariant of `RecordedDecision`.
        """
        query = (
            select(ReviewDecisionRow)
            .where(ReviewDecisionRow.job_id == job_id)
            .order_by(ReviewDecisionRow.decision_number)
        )
        rows = self._session.scalars(query).all()
        return tuple(_recorded_decision_from_row(row) for row in rows)

    def delete_decision(self, *, job_id: JobId, issue_id: IssueId) -> None:
        """Delete the job's decision on `issue_id`, e.g. an accepted fix a page retry made stale.

        The issue is open again afterwards, if a check still finds it. Later decisions keep
        their numbers; the gap does no harm, because new numbers count on from the highest.

        Raises:
            ValueError: If the job has no decision on `issue_id`: the caller works from the
                decisions it listed, so a missing one is a bug.
        """
        delete_statement = (
            delete(ReviewDecisionRow)
            .where(ReviewDecisionRow.job_id == job_id, ReviewDecisionRow.issue_id == issue_id)
            .returning(ReviewDecisionRow.decision_number)
        )
        deleted_decision_number = self._session.scalars(delete_statement).one_or_none()
        if deleted_decision_number is None:
            message = f"job {job_id} has no decision on issue {issue_id}"
            raise ValueError(message)

    def _next_decision_number(self, job_id: JobId) -> int:
        """One more than the job's highest decision number, or the first number."""
        query = select(func.max(ReviewDecisionRow.decision_number)).where(
            ReviewDecisionRow.job_id == job_id
        )
        highest_decision_number = self._session.scalars(query).one_or_none()
        if highest_decision_number is None:
            return FIRST_DECISION_NUMBER
        return highest_decision_number + 1


def _accepted_edits_json(decision: RecordedDecision) -> str | None:
    """The JSON of the accepted edits, or `None` for a keep, which has none."""
    if decision.kind is DecisionKind.KEEP:
        return None
    stored_accepted_edits = stored_accepted_edits_from_edits(decision.accepted_edits)
    return stored_accepted_edits.model_dump_json()


def _recorded_decision_from_row(row: ReviewDecisionRow) -> RecordedDecision:
    """Turn a `review_decisions` row into a `RecordedDecision`, validating the stored edits."""
    accepted_edits = ()
    if row.accepted_edits_json is not None:
        stored_accepted_edits = stored_accepted_edits_from_json(row.accepted_edits_json)
        accepted_edits = edits_from_stored_accepted_edits(stored_accepted_edits)
    produced_score_version = None
    if row.produced_score_version is not None:
        produced_score_version = ScoreVersion(row.produced_score_version)
    return RecordedDecision(
        job_id=JobId(row.job_id),
        issue_id=IssueId(row.issue_id),
        kind=row.kind,
        seen_score_version=ScoreVersion(row.seen_score_version),
        produced_score_version=produced_score_version,
        accepted_edits=accepted_edits,
    )

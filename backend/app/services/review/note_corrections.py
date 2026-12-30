"""Save the user's own correction of a note as the next score version."""

from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.job import JobId, JobState
from app.domain.jobs.score_versions import ScoreChangeCause, ScoreVersion, next_score_version
from app.domain.review.ai_solving.resolutions import Resolution
from app.domain.review.corrections.automatic.automatic_corrections import (
    apply_automatic_corrections,
)
from app.domain.review.corrections.user.correction_undo import (
    ScoresAroundCorrection,
    last_correction,
    undo_correction,
)
from app.domain.review.corrections.user.put_back import SubmittedPutBack, put_back_bar
from app.domain.review.corrections.user.redo_information import undone_change
from app.domain.review.corrections.user.user_correction import (
    CorrectedByUser,
    StoredReview,
    SubmittedCorrection,
    correct_note,
)
from app.domain.review.model.records.recorded_decisions import (
    RecordedDecision,
    sheet_mistake_element_ids,
)
from app.domain.review.model.records.undone_changes import UndoneChange
from app.domain.score.basics.element_id import ElementId
from app.domain.score.model.score import Score
from app.services.common.musicxml_cache import accepted_decisions_of
from app.storage.repositories.ai_resolution_repository import AiResolutionRepository
from app.storage.repositories.job_repository import JobRepository
from app.storage.repositories.review_decision_repository import ReviewDecisionRepository
from app.storage.repositories.score_version_repository import ScoreVersionRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoRequest:
    """Undo the last correction, as seen on a score version."""

    job_id: JobId
    seen_score_version: ScoreVersion


class NoteCorrectionService:
    """Correct single notes of a job under review."""

    def __init__(self, *, session_factory: sessionmaker[Session]) -> None:
        """Use `session_factory` for the database."""
        self._session_factory = session_factory

    def correct(self, submitted: SubmittedCorrection) -> None:
        """Save the corrected score and the record of it in one transaction.

        Raises:
            JobNotFoundError: If there is no job with the correction's job id.
            JobStateConflictError: If the job is not `ready_for_review`.
            ScoreVersionNotFoundError: If the job has no such score version.
            ScoreVersionConflictError: If the score or the note changed in the meantime.
            ImpossibleCorrectionError: If the score cannot hold what was asked for.
        """
        job_id = submitted.job_id
        with self._session_factory() as session:
            take_write_lock(session=session, job_id=job_id)
            review = stored_review(
                session=session, job_id=job_id, version=submitted.seen_score_version
            )
            corrected = correct_note(review=review, submitted=submitted)
            save_correction(session=session, corrected=corrected)
            session.commit()

    def put_back(self, submitted: SubmittedPutBack) -> None:
        """Save the score with one bar of one voice as it was before a change.

        Raises:
            JobNotFoundError: If there is no job with the request's job id.
            JobStateConflictError: If the job is not `ready_for_review`.
            ScoreVersionNotFoundError: If the job has no such score version.
            ScoreVersionConflictError: If the score changed in the meantime.
            ImpossibleCorrectionError: If the bar cannot be put back or reads like that already.
        """
        job_id = submitted.job_id
        with self._session_factory() as session:
            take_write_lock(session=session, job_id=job_id)
            review = stored_review(
                session=session, job_id=job_id, version=submitted.seen_score_version
            )
            earlier = ScoreVersionRepository(session=session).get_version(
                job_id=job_id, version=ScoreVersion(submitted.changed_in_version - 1)
            )
            corrected = put_back_bar(
                review=review, submitted=submitted, earlier_score=earlier.score
            )
            save_correction(session=session, corrected=corrected)
            session.commit()

    def sheet_mistake_ids(self, job_id: JobId) -> frozenset[ElementId]:
        """The notes and rests of a job marked as wrong on the sheet."""
        with self._session_factory() as session:
            decisions = ReviewDecisionRepository(session=session).list_decisions(job_id)
        return sheet_mistake_element_ids(decisions)

    def undo_last(self, request: UndoRequest) -> UndoneChange:
        """Save the score without the user's last correction, and remove its record.

        Raises:
            JobNotFoundError: If there is no job with the request's job id.
            JobStateConflictError: If the job is not `ready_for_review`.
            ScoreVersionConflictError: If the score changed in the meantime.
            NothingToUndoError: If there is no correction that can be taken back.
        """
        job_id = request.job_id
        with self._session_factory() as session:
            take_write_lock(session=session, job_id=job_id)
            score_versions = ScoreVersionRepository(session=session)
            decision_repository = ReviewDecisionRepository(session=session)
            decisions = decision_repository.list_decisions(job_id)
            correction = last_correction(decisions)
            scores = _scores_around(
                score_versions=score_versions,
                correction=correction,
                seen_score_version=request.seen_score_version,
            )
            taken_back = undo_correction(scores=scores, correction=correction)
            saved = score_versions.save_next_version(
                job_id=job_id, score=taken_back.score, based_on_version=request.seen_score_version
            )
            score_versions.record_cause(saved=saved, cause=ScoreChangeCause.UNDO)
            decision_repository.delete_decision(job_id=job_id, issue_id=correction.issue_id)
            remaining = tuple(decision for decision in decisions if decision != correction)
            shown_score = _shown_score(
                score=taken_back.score,
                decisions=remaining,
                resolutions=AiResolutionRepository(session=session).list_resolutions(job_id),
            )
            # Before the commit, so that a failure leaves the correction in place.
            undone = undone_change(
                correction=correction, shown_score=shown_score, saved_score=taken_back.score
            )
            session.commit()
        return undone


def take_write_lock(*, session: Session, job_id: JobId) -> None:
    """Refuse a job that is not under review, and lock before anything is read."""
    # Moving the job to its own state takes the write lock.
    JobRepository(session=session).move_job_from_state(
        job_id=job_id,
        from_state=JobState.READY_FOR_REVIEW,
        to_state=JobState.READY_FOR_REVIEW,
    )


def stored_review(*, session: Session, job_id: JobId, version: ScoreVersion) -> StoredReview:
    """What the shown score of `version` is made from."""
    saved_version = ScoreVersionRepository(session=session).get_version(
        job_id=job_id, version=version
    )
    decisions = ReviewDecisionRepository(session=session).list_decisions(job_id)
    return StoredReview(
        saved_score=saved_version.score,
        decisions=accepted_decisions_of(decisions),
        resolutions=AiResolutionRepository(session=session).list_resolutions(job_id),
    )


def save_correction(*, session: Session, corrected: CorrectedByUser) -> None:
    """Save the score as the version after the one the user saw, and the record of it."""
    score_versions = ScoreVersionRepository(session=session)
    saved = score_versions.save_next_version(
        job_id=corrected.decision.job_id,
        score=corrected.score,
        based_on_version=corrected.decision.seen_score_version,
    )
    score_versions.record_cause(saved=saved, cause=ScoreChangeCause.USER)
    ReviewDecisionRepository(session=session).save_decision(corrected.decision)


def _scores_around(
    *,
    score_versions: ScoreVersionRepository,
    correction: RecordedDecision,
    seen_score_version: ScoreVersion,
) -> ScoresAroundCorrection:
    job_id = correction.job_id
    before = score_versions.get_version(job_id=job_id, version=correction.seen_score_version)
    after = score_versions.get_version(
        job_id=job_id, version=next_score_version(correction.seen_score_version)
    )
    current = score_versions.get_version(job_id=job_id, version=seen_score_version)
    return ScoresAroundCorrection(current=current.score, before=before.score, after=after.score)


def _shown_score(
    *,
    score: Score,
    decisions: tuple[RecordedDecision, ...],
    resolutions: tuple[Resolution, ...],
) -> Score:
    """The score as the screen shows it with these records."""
    shown = apply_automatic_corrections(
        score=score, decisions=accepted_decisions_of(decisions), resolutions=resolutions
    )
    return shown.score

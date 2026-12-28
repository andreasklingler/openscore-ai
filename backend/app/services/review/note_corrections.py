"""Save the user's own correction of a note as the next score version."""

from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.job import JobState
from app.domain.review.corrections.user_correction import CorrectionRequest, correct_note
from app.services.review.review_service import ReviewService, ScoreVersionKey
from app.storage.repositories.job_repository import JobRepository
from app.storage.repositories.review_decision_repository import ReviewDecisionRepository
from app.storage.repositories.score_version_repository import ScoreVersionRepository


class NoteCorrectionService:
    """Correct single notes of a job under review."""

    def __init__(
        self, *, session_factory: sessionmaker[Session], review_service: ReviewService
    ) -> None:
        """Use `session_factory` for the database, `review_service` for the shown score."""
        self._session_factory = session_factory
        self._review_service = review_service

    def correct(self, request: CorrectionRequest) -> None:
        """Save the corrected score and the record of it in one transaction.

        Raises:
            JobNotFoundError: If there is no job with the request's job id.
            JobStateConflictError: If the job is not `ready_for_review`.
            ScoreVersionNotFoundError: If the job has no such score version.
            ScoreVersionConflictError: If the score or the note changed in the meantime.
        """
        score_version_key = ScoreVersionKey(
            job_id=request.job_id, version=request.seen_score_version
        )
        shown_score = self._review_service.shown_score_of_version(score_version_key)
        with self._session_factory() as session:
            # Moving the job to its own state takes the write lock before anything is read.
            JobRepository(session=session).move_job_from_state(
                job_id=request.job_id,
                from_state=JobState.READY_FOR_REVIEW,
                to_state=JobState.READY_FOR_REVIEW,
            )
            score_version_repository = ScoreVersionRepository(session=session)
            saved_version = score_version_repository.get_version(
                job_id=request.job_id, version=request.seen_score_version
            )
            corrected = correct_note(
                saved_score=saved_version.score, shown_score=shown_score, request=request
            )
            score_version_repository.save_next_version(
                job_id=request.job_id,
                score=corrected.score,
                based_on_version=request.seen_score_version,
            )
            ReviewDecisionRepository(session=session).save_decision(corrected.decision)
            session.commit()

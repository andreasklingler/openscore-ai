"""Save the user's own correction of a note as the next score version."""

from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.job import JobState
from app.domain.review.corrections.user_correction import (
    StoredReview,
    SubmittedCorrection,
    correct_note,
)
from app.services.common.musicxml_cache import accepted_decisions_of
from app.storage.repositories.ai_resolution_repository import AiResolutionRepository
from app.storage.repositories.job_repository import JobRepository
from app.storage.repositories.review_decision_repository import ReviewDecisionRepository
from app.storage.repositories.score_version_repository import ScoreVersionRepository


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
            # Moving the job to its own state takes the write lock before anything is read.
            JobRepository(session=session).move_job_from_state(
                job_id=job_id,
                from_state=JobState.READY_FOR_REVIEW,
                to_state=JobState.READY_FOR_REVIEW,
            )
            score_version_repository = ScoreVersionRepository(session=session)
            saved_version = score_version_repository.get_version(
                job_id=job_id, version=submitted.seen_score_version
            )
            decision_repository = ReviewDecisionRepository(session=session)
            review = StoredReview(
                saved_score=saved_version.score,
                decisions=accepted_decisions_of(decision_repository.list_decisions(job_id)),
                resolutions=AiResolutionRepository(session=session).list_resolutions(job_id),
            )
            corrected = correct_note(review=review, submitted=submitted)
            score_version_repository.save_next_version(
                job_id=job_id,
                score=corrected.score,
                based_on_version=submitted.seen_score_version,
            )
            decision_repository.save_decision(corrected.decision)
            session.commit()

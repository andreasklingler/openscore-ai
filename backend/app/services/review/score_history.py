"""Read the history of a job's score."""

from sqlalchemy.orm import Session, sessionmaker

from app.domain.history.entries import HistoryEntry, history_entries
from app.domain.jobs.job import JobId
from app.storage.repositories.job_repository import JobRepository
from app.storage.repositories.review_decision_repository import ReviewDecisionRepository
from app.storage.repositories.score_version_repository import ScoreVersionRepository

LATEST_VERSION_COUNT = 51
"""Fifty changes: every version is parsed, so an old history is not read in full."""


class ScoreHistoryService:
    """The changes of a job's score."""

    def __init__(self, *, session_factory: sessionmaker[Session]) -> None:
        """Read through sessions of `session_factory`."""
        self._session_factory = session_factory

    def latest_entries(self, job_id: JobId) -> tuple[HistoryEntry, ...]:
        """The job's latest changes, newest first.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
        """
        with self._session_factory() as session:
            JobRepository(session=session).get_job(job_id)
            versions = ScoreVersionRepository(session=session).list_latest_versions(
                job_id=job_id, limit=LATEST_VERSION_COUNT
            )
            decisions = ReviewDecisionRepository(session=session).list_decisions(job_id)
        return history_entries(versions=versions, decisions=decisions)

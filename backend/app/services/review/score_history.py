"""Read the history of a job's score."""

from sqlalchemy.orm import Session, sessionmaker

from app.domain.history.entries import HistoryEntry, automatic_entry, history_entries
from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import SavedScoreVersion
from app.domain.review.ai_solving.resolutions import Resolution
from app.domain.review.corrections.automatic.automatic_corrections import (
    apply_automatic_corrections,
)
from app.domain.review.model.records.recorded_decisions import RecordedDecision
from app.services.common.musicxml_cache import accepted_decisions_of
from app.storage.repositories.ai_resolution_repository import AiResolutionRepository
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
        """The job's latest changes, newest first, after those the app makes while showing it.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
        """
        with self._session_factory() as session:
            JobRepository(session=session).get_job(job_id)
            versions = ScoreVersionRepository(session=session).list_latest_versions(
                job_id=job_id, limit=LATEST_VERSION_COUNT
            )
            decisions = ReviewDecisionRepository(session=session).list_decisions(job_id)
            resolutions = AiResolutionRepository(session=session).list_resolutions(job_id)
        entries = history_entries(versions=versions, decisions=decisions)
        if not versions:
            return entries
        automatic = _automatic_entry_of(
            latest=versions[-1], decisions=decisions, resolutions=resolutions
        )
        if automatic is None:
            return entries
        return (automatic, *entries)


def _automatic_entry_of(
    *,
    latest: SavedScoreVersion,
    decisions: tuple[RecordedDecision, ...],
    resolutions: tuple[Resolution, ...],
) -> HistoryEntry | None:
    """What the app changes while showing the latest version."""
    shown = apply_automatic_corrections(
        score=latest.score,
        decisions=accepted_decisions_of(decisions),
        resolutions=resolutions,
    )
    return automatic_entry(latest=latest, shown_score=shown.score)

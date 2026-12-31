"""The library: every piece with what it can be found by, and the user's changes to that."""

from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import ScoreVersion
from app.domain.library.piece import (
    Piece,
    PieceLabels,
    ScoreSummary,
    piece_of,
    texts_differing_from_score,
)
from app.domain.library.score_summary import summarize_score
from app.storage.labels.piece_label_repository import PieceLabelRepository
from app.storage.repositories.job_repository import JobRepository
from app.storage.repositories.score_version_repository import ScoreVersionRepository


class LibraryService:
    """Lists the pieces and stores what the user writes about them."""

    def __init__(self, *, session_factory: sessionmaker[Session]) -> None:
        """Use `session_factory` for the database."""
        self._session_factory = session_factory
        # Summing up a score means loading all of it, so each job's last summary is kept.
        self._summaries: dict[JobId, tuple[ScoreVersion, ScoreSummary]] = {}

    def list_pieces(self) -> list[Piece]:
        """Return every piece, one per job, the newest first."""
        with self._session_factory() as session:
            jobs = JobRepository(session=session).list_jobs_newest_first()
            return [self._load_piece(session=session, job_id=job.id) for job in jobs]

    def save_piece_labels(self, *, job_id: JobId, entered: PieceLabels) -> Piece:
        """Keep what the user wrote where it differs from the score, and all their tags.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
        """
        with self._session_factory() as session:
            JobRepository(session=session).get_job(job_id)
            summary = self._summary_of_job(session=session, job_id=job_id)
            texts = texts_differing_from_score(entered=entered.texts, of_score=summary.texts)
            labels = PieceLabels(texts=texts, tags=entered.tags)
            PieceLabelRepository(session=session).save_labels(job_id=job_id, labels=labels)
            session.commit()
        return piece_of(job_id=job_id, summary=summary, labels=labels)

    def _load_piece(self, *, session: Session, job_id: JobId) -> Piece:
        summary = self._summary_of_job(session=session, job_id=job_id)
        labels = PieceLabelRepository(session=session).get_labels(job_id)
        return piece_of(job_id=job_id, summary=summary, labels=labels)

    def _summary_of_job(self, *, session: Session, job_id: JobId) -> ScoreSummary:
        """The summary of the job's current score; an empty one while it has no score."""
        score_versions = ScoreVersionRepository(session=session)
        current_version = score_versions.get_current_version_number(job_id)
        if current_version is None:
            return ScoreSummary()
        kept = self._summaries.get(job_id)
        if kept is not None:
            kept_version, kept_summary = kept
            if kept_version == current_version:
                return kept_summary
        summary = summarize_score(score_versions.get_current_version(job_id).score)
        self._summaries[job_id] = (current_version, summary)
        return summary

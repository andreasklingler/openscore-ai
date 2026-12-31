"""Load and save what the user wrote about pieces, in `piece_labels` and `piece_tags`."""

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.domain.jobs.job import JobId
from app.domain.library.piece import PieceLabels, PieceTexts
from app.storage.engine.tables import PieceLabelRow, PieceTagRow


class PieceLabelRepository:
    """Saves and reads piece labels. Flushes, but never commits: the caller does."""

    def __init__(self, *, session: Session) -> None:
        """Use `session` for every query."""
        self._session = session

    def save_labels(self, *, job_id: JobId, labels: PieceLabels) -> None:
        """Replace the job's labels with `labels`."""
        self._session.execute(delete(PieceLabelRow).where(PieceLabelRow.job_id == job_id))
        self._session.execute(delete(PieceTagRow).where(PieceTagRow.job_id == job_id))
        texts = labels.texts
        self._session.add(
            PieceLabelRow(
                job_id=job_id,
                title=texts.title,
                composer=texts.composer,
                first_words=texts.first_words,
            )
        )
        for position, tag in enumerate(labels.tags):
            self._session.add(PieceTagRow(job_id=job_id, position=position, tag=tag))
        self._session.flush()

    def get_labels(self, job_id: JobId) -> PieceLabels:
        """The job's labels; empty ones if the user wrote nothing."""
        row = self._session.get(PieceLabelRow, job_id)
        tag_query = (
            select(PieceTagRow.tag)
            .where(PieceTagRow.job_id == job_id)
            .order_by(PieceTagRow.position)
        )
        tags = tuple(self._session.scalars(tag_query))
        if row is None:
            return PieceLabels(tags=tags)
        texts = PieceTexts(title=row.title, composer=row.composer, first_words=row.first_words)
        return PieceLabels(texts=texts, tags=tags)

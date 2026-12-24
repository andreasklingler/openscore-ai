"""Stores the tokens each job's AI calls used, one row per job and model."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.jobs.ai_usage import (
    ModelTokenUsage,
)
from app.domain.jobs.job import (
    JobId,
)
from app.storage.engine.tables import (
    JobAiUsageRow,
)


class AiUsageRepository:
    """Reads and adds the `job_ai_usage` rows. Flushes, never commits."""

    def __init__(self, *, session: Session) -> None:
        """Work in the transaction of `session`."""
        self._session = session

    def add_usage(self, *, job_id: JobId, usage: ModelTokenUsage) -> None:
        """Add the tokens to the job's running total for the model."""
        row = self._session.get(JobAiUsageRow, (job_id, usage.model))
        if row is None:
            row = JobAiUsageRow(job_id=job_id, model=usage.model, input_tokens=0, output_tokens=0)
            self._session.add(row)
        row.input_tokens += usage.input_tokens
        row.output_tokens += usage.output_tokens
        self._session.flush()

    def list_usage(self, job_id: JobId) -> tuple[ModelTokenUsage, ...]:
        """Return the job's tokens per model, ordered by model name."""
        statement = (
            select(JobAiUsageRow)
            .where(JobAiUsageRow.job_id == job_id)
            .order_by(JobAiUsageRow.model)
        )
        return tuple(
            ModelTokenUsage(
                model=row.model,
                input_tokens=row.input_tokens,
                output_tokens=row.output_tokens,
            )
            for row in self._session.scalars(statement)
        )

"""Save and read whose handwriting each job's piece is in, in the `jobs` table.

The repository flushes but never commits: the caller does.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.jobs.job import JobId, JobNotFoundError
from app.domain.jobs.writer import JobWriter
from app.storage.engine.tables import JobRow


class JobWriterRepository:
    """Reads and changes the writers of jobs."""

    def __init__(self, *, session: Session) -> None:
        """Use `session` for every query."""
        self._session = session

    def get_writer(self, job_id: JobId) -> JobWriter:
        """Return the job's writer, or raise `JobNotFoundError`."""
        row = self._load_row(job_id)
        return JobWriter(name=row.writer, checks_habits=row.checks_writer_habits)

    def set_writer(self, *, job_id: JobId, writer: JobWriter) -> None:
        """Save the job's writer, or raise `JobNotFoundError`."""
        row = self._load_row(job_id)
        row.writer = writer.name
        row.checks_writer_habits = writer.checks_habits
        self._session.flush()

    def list_writer_names(self) -> list[str]:
        """Every writer named on any job, in alphabetical order."""
        query = select(JobRow.writer).where(JobRow.writer.is_not(None)).distinct()
        return sorted(name for name in self._session.scalars(query) if name is not None)

    def list_job_ids_of_writer(self, name: str) -> list[JobId]:
        """The jobs whose piece is in this writer's handwriting."""
        query = select(JobRow.id).where(JobRow.writer == name)
        return [JobId(job_id) for job_id in self._session.scalars(query)]

    def _load_row(self, job_id: JobId) -> JobRow:
        row = self._session.get(JobRow, job_id)
        if row is None:
            raise JobNotFoundError(message=f"No job with id {job_id}.")
        return row

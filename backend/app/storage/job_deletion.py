"""Delete a job's rows and find out which of its files no other job still uses.

Stored AI readings and surveys are not rows of a job: they are kept, so reading the same page
again costs nothing.
"""

from dataclasses import dataclass

from sqlalchemy import delete, false, select, update
from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    DELETABLE_JOB_STATES,
    JobId,
    JobNotFoundError,
    JobStateConflictError,
)
from app.storage.tables import (
    JobAiUsageRow,
    JobRow,
    PageRow,
    ReadingChoiceRow,
    ReviewDecisionRow,
    ScoreVersionRow,
)

# Every table with rows that belong to one job. A test fails if a new table is missing here.
JOB_DATA_ROW_TYPES = (
    PageRow,
    ScoreVersionRow,
    ReviewDecisionRow,
    JobAiUsageRow,
    ReadingChoiceRow,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class JobFiles:
    """The stored files a job refers to, by their hex SHA-256.

    Attributes:
        pdf_hashes: The uploaded PDF.
        page_image_hashes: The prepared page images.
    """

    pdf_hashes: frozenset[str]
    page_image_hashes: frozenset[str]


class JobDeletionRepository:
    """Deletes jobs. Flushes, but never commits: the caller does."""

    def __init__(self, *, session: Session) -> None:
        """Work in the transaction of `session`."""
        self._session = session

    def delete_job(self, job_id: JobId) -> JobFiles:
        """Delete the job and every row that belongs to it, and return the files it used.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the worker is busy with the job.
        """
        self._lock_deletable_job(job_id)
        pdf_query = select(JobRow.pdf_sha256).where(JobRow.id == job_id)
        page_image_query = select(PageRow.image_sha256).where(PageRow.job_id == job_id)
        job_files = JobFiles(
            pdf_hashes=frozenset(self._session.scalars(pdf_query)),
            page_image_hashes=frozenset(self._session.scalars(page_image_query)),
        )
        for row_type in JOB_DATA_ROW_TYPES:
            self._session.execute(delete(row_type).where(row_type.job_id == job_id))
        self._session.execute(delete(JobRow).where(JobRow.id == job_id))
        return job_files

    def lock_and_find_unused_files(self, job_files: JobFiles) -> JobFiles:
        """Return those of `job_files` that no job refers to.

        Takes the database write lock first, so no job can start to use one of the files until
        the caller's transaction ends.
        """
        self._session.execute(update(JobRow).where(false()).values(state=JobRow.state))
        used_pdf_query = select(JobRow.pdf_sha256).where(
            JobRow.pdf_sha256.in_(job_files.pdf_hashes)
        )
        used_page_image_query = select(PageRow.image_sha256).where(
            PageRow.image_sha256.in_(job_files.page_image_hashes)
        )
        return JobFiles(
            pdf_hashes=job_files.pdf_hashes - set(self._session.scalars(used_pdf_query)),
            page_image_hashes=job_files.page_image_hashes
            - set(self._session.scalars(used_page_image_query)),
        )

    def _lock_deletable_job(self, job_id: JobId) -> None:
        """Check the job's state with a write, so the worker cannot claim it meanwhile."""
        lock_statement = (
            update(JobRow)
            .where(JobRow.id == job_id, JobRow.state.in_(DELETABLE_JOB_STATES))
            .values(state=JobRow.state)
            .returning(JobRow.id)
        )
        if self._session.scalars(lock_statement).one_or_none() is not None:
            return
        state = self._session.scalars(select(JobRow.state).where(JobRow.id == job_id)).one_or_none()
        if state is None:
            raise JobNotFoundError(message=f"No job with id {job_id}.")
        message = f"This is not possible while the job is {state}."
        raise JobStateConflictError(message=message)

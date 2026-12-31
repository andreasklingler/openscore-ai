"""Delete a job's rows and find out which of its files no other job still uses.

Stored AI readings and surveys are not rows of a job: they are kept, so reading the same page
again costs nothing.
"""

from dataclasses import dataclass

from sqlalchemy import delete, exists, false, or_, select, union, update
from sqlalchemy.orm import Session

from app.domain.jobs.job import DELETABLE_JOB_STATES, JobId, JobNotFoundError, JobStateConflictError
from app.domain.jobs.part_sheet import PartSheetCheckState, PartSheetState
from app.storage.engine.tables import (
    JobAiResolutionsRow,
    JobAiUsageRow,
    JobRow,
    PageRow,
    PartSheetPageRow,
    PartSheetRow,
    PieceLabelRow,
    PieceTagRow,
    ReadingChoiceRow,
    ReviewDecisionRow,
    ScoreProposalRow,
    ScoreVersionRow,
)

# Every table with rows that belong to one job. A test fails if a new table is missing here.
JOB_DATA_ROW_TYPES = (
    PageRow,
    ScoreVersionRow,
    ScoreProposalRow,
    ReviewDecisionRow,
    JobAiUsageRow,
    JobAiResolutionsRow,
    ReadingChoiceRow,
    PieceLabelRow,
    PieceTagRow,
    # Pages before their sheets, which they refer to.
    PartSheetPageRow,
    PartSheetRow,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class JobFiles:
    """The stored files a job refers to, by their hex SHA-256.

    Attributes:
        pdf_hashes: The uploaded PDF and the PDFs of the part sheets.
        page_image_hashes: The prepared page images of all of them.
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
            JobStateConflictError: If the worker is busy with the job or one of its part sheets.
        """
        self._lock_deletable_job(job_id)
        job_files = self._files_of_job(job_id)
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
        used_pdf_hashes = self._pdf_hashes_in_use(job_files.pdf_hashes)
        used_image_hashes = self._page_image_hashes_in_use(job_files.page_image_hashes)
        return JobFiles(
            pdf_hashes=job_files.pdf_hashes - used_pdf_hashes,
            page_image_hashes=job_files.page_image_hashes - used_image_hashes,
        )

    def _files_of_job(self, job_id: JobId) -> JobFiles:
        pdf_queries = (
            select(JobRow.pdf_sha256).where(JobRow.id == job_id),
            select(PartSheetRow.pdf_sha256).where(PartSheetRow.job_id == job_id),
        )
        image_queries = (
            select(PageRow.image_sha256).where(PageRow.job_id == job_id),
            select(PartSheetPageRow.image_sha256).where(PartSheetPageRow.job_id == job_id),
        )
        return JobFiles(
            pdf_hashes=frozenset(self._session.scalars(union(*pdf_queries))),
            page_image_hashes=frozenset(self._session.scalars(union(*image_queries))),
        )

    def _pdf_hashes_in_use(self, pdf_hashes: frozenset[str]) -> frozenset[str]:
        query = union(
            select(JobRow.pdf_sha256).where(JobRow.pdf_sha256.in_(pdf_hashes)),
            select(PartSheetRow.pdf_sha256).where(PartSheetRow.pdf_sha256.in_(pdf_hashes)),
        )
        return frozenset(self._session.scalars(query))

    def _page_image_hashes_in_use(self, image_hashes: frozenset[str]) -> frozenset[str]:
        query = union(
            select(PageRow.image_sha256).where(PageRow.image_sha256.in_(image_hashes)),
            select(PartSheetPageRow.image_sha256).where(
                PartSheetPageRow.image_sha256.in_(image_hashes)
            ),
        )
        return frozenset(self._session.scalars(query))

    def _lock_deletable_job(self, job_id: JobId) -> None:
        """Check the job's state with a write, so the worker cannot claim it meanwhile."""
        is_reading_part_sheet = exists().where(
            PartSheetRow.job_id == job_id,
            or_(
                PartSheetRow.state == PartSheetState.READING,
                PartSheetRow.check_state == PartSheetCheckState.CHECKING,
            ),
        )
        lock_statement = (
            update(JobRow)
            .where(
                JobRow.id == job_id,
                JobRow.state.in_(DELETABLE_JOB_STATES),
                ~is_reading_part_sheet,
            )
            .values(state=JobRow.state)
            .returning(JobRow.id)
        )
        if self._session.scalars(lock_statement).one_or_none() is not None:
            return
        state = self._session.scalars(select(JobRow.state).where(JobRow.id == job_id)).one_or_none()
        if state is None:
            raise JobNotFoundError(message=f"No job with id {job_id}.")
        if state in DELETABLE_JOB_STATES:
            message = "This is not possible while a part sheet of the job is being read."
        else:
            message = f"This is not possible while the job is {state}."
        raise JobStateConflictError(message=message)

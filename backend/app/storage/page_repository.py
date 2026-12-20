"""Load and save the pages of jobs in the `pages` table."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.jobs import (
    JobId,
    JobPage,
    JobPageNotFoundError,
    PageFailureReason,
    PageStatus,
    require_sha256_hex,
)
from app.domain.score.provenance import FIRST_PAGE_NUMBER
from app.domain.validation import require_at_least
from app.storage.tables import PageRow


@dataclass(frozen=True, slots=True, kw_only=True)
class PageKey:
    """Names one page of one job.

    Attributes:
        job_id: The job the page belongs to.
        page_number: The page in the uploaded PDF, counted from 1.
    """

    job_id: JobId
    page_number: int

    def __post_init__(self) -> None:
        """Check the page number, so no invalid page reaches the database."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class PreparedPage:
    """A page whose image was rendered and stored, ready to be read.

    Attributes:
        page: Which page of which job.
        image_sha256: Hex SHA-256 of the stored page image.
    """

    page: PageKey
    image_sha256: str

    def __post_init__(self) -> None:
        """Check the image hash, so no invalid page reaches the database."""
        require_sha256_hex(field_name="image_sha256", value=self.image_sha256)


class PageRepository:
    """Creates, reads and changes pages. Flushes, but never commits: the caller does."""

    def __init__(self, *, session: Session) -> None:
        """Use `session` for every query."""
        self._session = session

    def save_prepared_page(self, prepared_page: PreparedPage) -> JobPage:
        """Insert the page as `pending`, or reset it to `pending` if it already exists.

        Preparing a job again after a crash upserts on (job, page number), so the step can
        run any number of times and leaves one row per page.
        """
        row = self._session.get(PageRow, _primary_key(prepared_page.page))
        if row is None:
            row = PageRow(
                job_id=prepared_page.page.job_id,
                page_number=prepared_page.page.page_number,
            )
            self._session.add(row)
        row.image_sha256 = prepared_page.image_sha256
        row.status = PageStatus.PENDING
        row.failure_reason = None
        self._session.flush()
        return _job_page_from_row(row)

    def list_pages(self, job_id: JobId) -> list[JobPage]:
        """Return the pages of the job in page order; empty before the pages are prepared."""
        query = select(PageRow).where(PageRow.job_id == job_id).order_by(PageRow.page_number)
        rows = self._session.scalars(query).all()
        return [_job_page_from_row(row) for row in rows]

    def set_page_status(self, *, page: PageKey, status: PageStatus) -> JobPage:
        """Move the page to `status`, which must not be `failed` (use `mark_page_failed`)."""
        if status is PageStatus.FAILED:
            message = "use mark_page_failed, which also stores the reason"
            raise ValueError(message)
        row = self._load_row(page)
        row.status = status
        row.failure_reason = None
        self._session.flush()
        return _job_page_from_row(row)

    def mark_page_failed(self, *, page: PageKey, failure_reason: PageFailureReason) -> JobPage:
        """Move the page to `failed` and keep why, so review can show it."""
        row = self._load_row(page)
        row.status = PageStatus.FAILED
        row.failure_reason = failure_reason
        self._session.flush()
        return _job_page_from_row(row)

    def _load_row(self, page: PageKey) -> PageRow:
        """The row of `page`, or raise `JobPageNotFoundError`."""
        row = self._session.get(PageRow, _primary_key(page))
        if row is None:
            message = f"Job {page.job_id} has no page {page.page_number}."
            raise JobPageNotFoundError(message=message)
        return row


def _primary_key(page: PageKey) -> tuple[JobId, int]:
    """The primary key of `pages`, in column order."""
    return (page.job_id, page.page_number)


def _job_page_from_row(row: PageRow) -> JobPage:
    """Turn a `pages` row into the domain `JobPage`, checking its invariants on the way."""
    return JobPage(
        job_id=JobId(row.job_id),
        page_number=row.page_number,
        image_sha256=row.image_sha256,
        status=row.status,
        failure_reason=row.failure_reason,
    )

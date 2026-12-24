"""Load and save the pages of jobs in the `pages` table."""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import ColumnElement, Select, and_, select, update
from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    MAXIMUM_PAGE_RETRY_RECOVERIES,
    JobId,
    JobPage,
    JobPageNotFoundError,
    JobState,
    PageFailureReason,
    PageNotFailedError,
    PageStatus,
    require_sha256_hex,
)
from app.domain.score.basics.provenance import (
    FIRST_PAGE_NUMBER,
)
from app.domain.shared.validation import (
    require_at_least,
)
from app.domain.sheet.layout import (
    PageLayout,
)
from app.storage.engine.tables import (
    JobRow,
    PageRow,
)
from app.storage.formats.stored_page_layout import (
    page_layout_from_stored_page_layout,
    stored_page_layout_from_json,
    stored_page_layout_from_page_layout,
)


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


def page_key_of(job_page: JobPage) -> PageKey:
    """Name the row a loaded page came from."""
    return PageKey(job_id=job_page.job_id, page_number=job_page.page_number)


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


@dataclass(frozen=True, slots=True, kw_only=True)
class PageRetryRecovery:
    """What crash recovery did with the interrupted page retries.

    Attributes:
        requeued_pages: Pages moved back to `retry_queued` to be read again.
        failed_pages: Pages that reached the recovery limit and failed with `worker_crashed`.
    """

    requeued_pages: tuple[JobPage, ...]
    failed_pages: tuple[JobPage, ...]


class PageRepository:
    """Creates, reads and changes pages. Flushes, but never commits: the caller does."""

    def __init__(self, *, session: Session) -> None:
        """Use `session` for every query."""
        self._session = session

    def save_prepared_page(self, prepared_page: PreparedPage) -> JobPage:
        """Insert the page as `pending`, or reset it to `pending` if it already exists.

        Preparing a job again after a crash upserts on (job, page number), so the step can
        run any number of times and leaves one row per page. A stored layout is dropped: it
        belongs to the earlier page image.
        """
        row = self._session.get(PageRow, _primary_key(prepared_page.page))
        if row is None:
            row = PageRow(
                job_id=prepared_page.page.job_id,
                page_number=prepared_page.page.page_number,
                retry_recovery_count=0,
            )
            self._session.add(row)
        row.image_sha256 = prepared_page.image_sha256
        row.status = PageStatus.PENDING
        row.failure_reason = None
        row.page_layout_json = None
        self._session.flush()
        return _job_page_from_row(row)

    def list_pages(self, job_id: JobId) -> list[JobPage]:
        """Return the pages of the job in page order; empty before the pages are prepared."""
        query = select(PageRow).where(PageRow.job_id == job_id).order_by(PageRow.page_number)
        rows = self._session.scalars(query).all()
        return [_job_page_from_row(row) for row in rows]

    def get_page(self, page: PageKey) -> JobPage:
        """Return the page, or raise `JobPageNotFoundError` if the job has no such page."""
        row = self._load_row(page)
        return _job_page_from_row(row)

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

    def save_page_layout(self, *, page: PageKey, page_layout: PageLayout) -> None:
        """Store the layout found on the page's image, replacing an earlier one.

        Raises:
            JobPageNotFoundError: If the job has no such page.
        """
        row = self._load_row(page)
        stored_page_layout = stored_page_layout_from_page_layout(page_layout)
        row.page_layout_json = stored_page_layout.model_dump_json()
        self._session.flush()

    def get_page_layout(self, page: PageKey) -> PageLayout | None:
        """Return the page's stored layout, or `None` if none was stored since it was prepared.

        A layout without systems is not `None`: the page was analyzed and no staff was found.

        Raises:
            JobPageNotFoundError: If the job has no such page.
            UnsupportedPageLayoutFormatError: If the stored JSON has another format version.
            pydantic.ValidationError: If the stored JSON does not match `StoredPageLayout`.
            InvalidDomainValueError: If the stored layout breaks an invariant of the layout types.
        """
        row = self._load_row(page)
        if row.page_layout_json is None:
            return None
        stored_page_layout = stored_page_layout_from_json(row.page_layout_json)
        return page_layout_from_stored_page_layout(stored_page_layout)

    def queue_page_retry(self, page: PageKey) -> JobPage:
        """Move a failed page to `retry_queued`, only if it is still `failed`.

        One conditional `UPDATE`, so the same page is never queued twice. The failure reason is
        cleared and the retry recovery count starts again at 0: the recovery limit counts the
        crashes of this retry, not of earlier ones.

        Raises:
            JobPageNotFoundError: If the job has no such page.
            PageNotFailedError: If the page is not `failed`.
        """
        queue_statement = (
            update(PageRow)
            .where(
                PageRow.job_id == page.job_id,
                PageRow.page_number == page.page_number,
                PageRow.status == PageStatus.FAILED,
            )
            .values(status=PageStatus.RETRY_QUEUED, failure_reason=None, retry_recovery_count=0)
            .returning(PageRow)
        )
        queued_row = self._session.scalars(queue_statement).one_or_none()
        if queued_row is None:
            current_row = self._load_row(page)
            message = (
                f"Page {page.page_number} is {current_row.status}; "
                "only a failed page can be read again."
            )
            raise PageNotFailedError(message=message)
        return _job_page_from_row(queued_row)

    def claim_oldest_queued_page_retry(self) -> JobPage | None:
        """Move the oldest queued page retry to `reading` and return it; `None` if there is none.

        Claiming is one conditional `UPDATE`: it only changes a page that is still
        `retry_queued` while its job is `retrying_page`, so a retry is never claimed twice.
        "Oldest" goes by when the job last changed, usually when the retry was queued (token
        counts and recovery change it too); with one retry per job that order is enough.
        """
        oldest_queued_page = (
            select(PageRow.job_id, PageRow.page_number)
            .join(JobRow, JobRow.id == PageRow.job_id)
            .where(
                PageRow.status == PageStatus.RETRY_QUEUED,
                JobRow.state == JobState.RETRYING_PAGE,
            )
            .order_by(JobRow.updated_at, JobRow.id, PageRow.page_number)
            .limit(1)
        )
        queued_page = self._session.execute(oldest_queued_page).one_or_none()
        if queued_page is None:
            return None
        claim_statement = (
            update(PageRow)
            .where(
                PageRow.job_id == queued_page.job_id,
                PageRow.page_number == queued_page.page_number,
                PageRow.status == PageStatus.RETRY_QUEUED,
                PageRow.job_id.in_(_retrying_job_ids()),
            )
            .values(status=PageStatus.READING)
            .returning(PageRow)
        )
        claimed_row = self._session.scalars(claim_statement).one_or_none()
        if claimed_row is None:
            return None
        return _job_page_from_row(claimed_row)

    def recover_interrupted_page_retries(self) -> PageRetryRecovery:
        """Queue again every page retry a crash interrupted, up to the limit.

        Run when the worker starts: a page is only `reading` during a retry (its job is
        `retrying_page`) while a worker reads it, so one found at start was interrupted. A page
        recovered fewer than `MAXIMUM_PAGE_RETRY_RECOVERIES` times goes back to `retry_queued`
        and its retry recovery count goes up by one. A page that would be recovered once more
        fails with `worker_crashed` instead; the caller returns its job to `ready_for_review`.
        """
        failed_rows = self._fail_retries_at_the_recovery_limit()
        requeued_rows = self._queue_interrupted_retries_again()
        return PageRetryRecovery(
            requeued_pages=_pages_in_order(requeued_rows),
            failed_pages=_pages_in_order(failed_rows),
        )

    def _fail_retries_at_the_recovery_limit(self) -> Sequence[PageRow]:
        """Fail the interrupted retries recovered `MAXIMUM_PAGE_RETRY_RECOVERIES` times."""
        fail_statement = (
            update(PageRow)
            .where(
                _is_interrupted_retry(),
                PageRow.retry_recovery_count >= MAXIMUM_PAGE_RETRY_RECOVERIES,
            )
            .values(status=PageStatus.FAILED, failure_reason=PageFailureReason.WORKER_CRASHED)
            .returning(PageRow)
        )
        return self._session.scalars(fail_statement).all()

    def _queue_interrupted_retries_again(self) -> Sequence[PageRow]:
        """Move the remaining interrupted retries back to `retry_queued`, counting the recovery."""
        requeue_statement = (
            update(PageRow)
            .where(_is_interrupted_retry())
            .values(
                status=PageStatus.RETRY_QUEUED,
                retry_recovery_count=PageRow.retry_recovery_count + 1,
            )
            .returning(PageRow)
        )
        return self._session.scalars(requeue_statement).all()

    def _load_row(self, page: PageKey) -> PageRow:
        """The row of `page`, or raise `JobPageNotFoundError`."""
        row = self._session.get(PageRow, _primary_key(page))
        if row is None:
            message = f"Job {page.job_id} has no page {page.page_number}."
            raise JobPageNotFoundError(message=message)
        return row


def _retrying_job_ids() -> Select[UUID]:
    """The ids of the jobs that are `retrying_page`."""
    return select(JobRow.id).where(JobRow.state == JobState.RETRYING_PAGE)


def _is_interrupted_retry() -> ColumnElement[bool]:
    """Matches pages left `reading` while their job is `retrying_page`.

    Pages left `reading` while their job is `transcribing` are not retries: recovering the job
    prepares them again.
    """
    return and_(PageRow.status == PageStatus.READING, PageRow.job_id.in_(_retrying_job_ids()))


def _pages_in_order(rows: Sequence[PageRow]) -> tuple[JobPage, ...]:
    """The pages of `rows` ordered by job and page number, so results have a stable order."""
    sorted_rows = sorted(rows, key=lambda row: (row.job_id, row.page_number))
    return tuple(_job_page_from_row(row) for row in sorted_rows)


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
        retry_recovery_count=row.retry_recovery_count,
    )

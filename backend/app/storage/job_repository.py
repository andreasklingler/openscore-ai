"""Load and save jobs in the `jobs` table."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.domain.jobs import (
    MINIMUM_PAGE_COUNT,
    Job,
    JobFailureReason,
    JobId,
    JobNotFoundError,
    JobState,
    require_sha256_hex,
)
from app.domain.validation import require_at_least
from app.storage.tables import JobRow

type Clock = Callable[[], datetime]


def utc_now() -> datetime:
    """The current time in UTC, the default clock of the repositories."""
    return datetime.now(tz=UTC)


@dataclass(frozen=True, slots=True, kw_only=True)
class NewJob:
    """What is known about a job when its PDF is uploaded.

    Attributes:
        upload_file_name: The file name the user uploaded.
        pdf_sha256: Hex SHA-256 of the stored PDF.
    """

    upload_file_name: str
    pdf_sha256: str

    def __post_init__(self) -> None:
        """Check the PDF hash, so no invalid job reaches the database."""
        require_sha256_hex(field_name="pdf_sha256", value=self.pdf_sha256)


class JobRepository:
    """Creates, reads and changes jobs. Flushes, but never commits: the caller does."""

    def __init__(self, *, session: Session, clock: Clock = utc_now) -> None:
        """Use `session` for every query and `clock` for created and updated times."""
        self._session = session
        self._clock = clock

    def create_job(self, new_job: NewJob) -> Job:
        """Save a new job in state `uploaded` with a fresh id, and return it."""
        now = self._clock()
        row = JobRow(
            id=uuid4(),
            upload_file_name=new_job.upload_file_name,
            pdf_sha256=new_job.pdf_sha256,
            state=JobState.UPLOADED,
            failure_reason=None,
            page_count=None,
            tokens_used=0,
            created_at=now,
            updated_at=now,
        )
        self._session.add(row)
        self._session.flush()
        return _job_from_row(row)

    def get_job(self, job_id: JobId) -> Job:
        """Return the job with `job_id`, or raise `JobNotFoundError`."""
        row = self._load_row(job_id)
        return _job_from_row(row)

    def list_jobs_newest_first(self) -> list[Job]:
        """Return every job, the most recently created first."""
        query = select(JobRow).order_by(JobRow.created_at.desc(), JobRow.id)
        rows = self._session.scalars(query).all()
        return [_job_from_row(row) for row in rows]

    def set_job_state(self, *, job_id: JobId, state: JobState) -> Job:
        """Move the job to `state`.

        `failed` is final: the job must not be failed already, and `state` must not be
        `failed` (use `mark_job_failed`, which also stores the reason).
        """
        if state is JobState.FAILED:
            message = "use mark_job_failed, which also stores the reason"
            raise ValueError(message)
        row = self._load_row(job_id)
        if row.state is JobState.FAILED:
            message = f"job {job_id} has failed; a failed job keeps its state and reason"
            raise ValueError(message)
        row.state = state
        row.updated_at = self._clock()
        self._session.flush()
        return _job_from_row(row)

    def mark_job_failed(self, *, job_id: JobId, failure_reason: JobFailureReason) -> Job:
        """Move the job to `failed` and keep why, so the user sees what went wrong.

        A job fails once: its first reason is kept, so a second failure raises `ValueError`.
        """
        row = self._load_row(job_id)
        if row.state is JobState.FAILED:
            message = f"job {job_id} has failed; a failed job keeps its state and reason"
            raise ValueError(message)
        row.state = JobState.FAILED
        row.failure_reason = failure_reason
        row.updated_at = self._clock()
        self._session.flush()
        return _job_from_row(row)

    def set_page_count(self, *, job_id: JobId, page_count: int) -> Job:
        """Store how many pages the job's PDF has, once the pages are prepared."""
        require_at_least(field_name="page_count", value=page_count, minimum=MINIMUM_PAGE_COUNT)
        row = self._load_row(job_id)
        row.page_count = page_count
        row.updated_at = self._clock()
        self._session.flush()
        return _job_from_row(row)

    def add_tokens_used(self, *, job_id: JobId, tokens: int) -> Job:
        """Add `tokens` to the job's running total in the database itself.

        The sum is computed by the database (`tokens_used = tokens_used + tokens`), so it stays
        right even if another session changed the job since it was loaded.
        """
        require_at_least(field_name="tokens", value=tokens, minimum=0)
        row = self._load_row(job_id)
        statement = (
            update(JobRow)
            .where(JobRow.id == job_id)
            .values(tokens_used=JobRow.tokens_used + tokens, updated_at=self._clock())
        )
        self._session.execute(statement)
        self._session.refresh(row)
        return _job_from_row(row)

    def claim_oldest_uploaded_job(self) -> Job | None:
        """Move the oldest `uploaded` job to `preparing` and return it; `None` if there is none.

        Claiming is one conditional `UPDATE`: it only changes a job that is still `uploaded`,
        so a job is never claimed twice. v1 runs one worker process (ADR 0002); a second one
        would also need a different crash recovery than `return_preparing_jobs_to_uploaded`.
        """
        oldest_uploaded_job_id = (
            select(JobRow.id)
            .where(JobRow.state == JobState.UPLOADED)
            .order_by(JobRow.created_at, JobRow.id)
            .limit(1)
            .scalar_subquery()
        )
        claim_statement = (
            update(JobRow)
            .where(JobRow.id == oldest_uploaded_job_id, JobRow.state == JobState.UPLOADED)
            .values(state=JobState.PREPARING, updated_at=self._clock())
            .returning(JobRow)
        )
        claimed_row = self._session.scalars(claim_statement).one_or_none()
        if claimed_row is None:
            return None
        return _job_from_row(claimed_row)

    def return_preparing_jobs_to_uploaded(self) -> list[JobId]:
        """Move every job left in `preparing` back to `uploaded`, and return their ids.

        Run when the worker starts: a job is only `preparing` while a worker runs it, so one
        found at start was interrupted by a crash and is prepared again from the start.
        """
        reset_statement = (
            update(JobRow)
            .where(JobRow.state == JobState.PREPARING)
            .values(state=JobState.UPLOADED, updated_at=self._clock())
            .returning(JobRow.id)
        )
        returned_job_ids = self._session.scalars(reset_statement).all()
        return [JobId(job_id) for job_id in returned_job_ids]

    def _load_row(self, job_id: JobId) -> JobRow:
        """The row of the job with `job_id`, or raise `JobNotFoundError`."""
        row = self._session.get(JobRow, job_id)
        if row is None:
            raise JobNotFoundError(message=f"No job with id {job_id}.")
        return row


def _job_from_row(row: JobRow) -> Job:
    """Turn a `jobs` row into the domain `Job`, checking its invariants on the way."""
    return Job(
        id=JobId(row.id),
        upload_file_name=row.upload_file_name,
        pdf_sha256=row.pdf_sha256,
        state=row.state,
        failure_reason=row.failure_reason,
        page_count=row.page_count,
        tokens_used=row.tokens_used,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )

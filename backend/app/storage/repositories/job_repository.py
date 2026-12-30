"""Load and save jobs in the `jobs` table."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    MAXIMUM_JOB_RECOVERIES,
    MAXIMUM_OVERNIGHT_READ_RECOVERIES,
    MINIMUM_PAGE_COUNT,
    RUNNING_JOB_STATES,
    Job,
    JobFailureReason,
    JobId,
    JobNotFoundError,
    JobState,
    JobStateConflictError,
    require_sha256_hex,
)
from app.domain.parts.model.part_assignment import PartAssignment
from app.domain.shared.validation import require_at_least
from app.storage.engine.tables import JobRow, ReadingChoiceRow
from app.storage.formats.stored_part_assignment import (
    part_assignment_from_stored_json,
    stored_json_from_part_assignment,
)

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
        check_parts_first: Whether reading waits until the user confirmed what the sheet survey
            found.
        read_overnight: Whether the pages are read at the cheaper delayed price.
    """

    upload_file_name: str
    pdf_sha256: str
    check_parts_first: bool = False
    read_overnight: bool = False

    def __post_init__(self) -> None:
        """Check the PDF hash, so no invalid job reaches the database."""
        require_sha256_hex(field_name="pdf_sha256", value=self.pdf_sha256)


@dataclass(frozen=True, slots=True, kw_only=True)
class JobRecovery:
    """What crash recovery did with the interrupted jobs.

    Attributes:
        restarted_jobs: Jobs moved back to `uploaded` to run again, the oldest first.
        failed_jobs: Jobs that reached the recovery limit and failed, the oldest first.
    """

    restarted_jobs: tuple[Job, ...]
    failed_jobs: tuple[Job, ...]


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
            recovery_count=0,
            check_parts_first=new_job.check_parts_first,
            read_overnight=new_job.read_overnight,
            created_at=now,
            updated_at=now,
        )
        self._session.add(row)
        self._session.flush()
        return _job_from_row(row)

    def set_coloured_note_count(self, *, job_id: JobId, coloured_note_count: int) -> None:
        """Remember what a check found. `updated_at` stays: the job itself did not change."""
        self._load_row(job_id).coloured_note_count = coloured_note_count
        self._session.flush()

    def mark_changed(self, job_id: JobId) -> None:
        """For a change to something that belongs to the job, such as its part sheets."""
        self._load_row(job_id).updated_at = self._clock()
        self._session.flush()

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

    def move_job_from_state(
        self, *, job_id: JobId, from_state: JobState, to_state: JobState
    ) -> Job:
        """Move the job from `from_state` to `to_state`, only if it is still in `from_state`.

        One conditional `UPDATE`, so a request racing another state change (a page retry,
        a correction) cannot act on a state that has just changed. Moving to the same
        state only updates `updated_at`; it takes the database write lock, so the caller's
        other writes in the transaction see the job in that state until it commits.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job is not in `from_state`.
        """
        if to_state is JobState.FAILED:
            message = "use mark_job_failed, which also stores the reason"
            raise ValueError(message)
        move_statement = (
            update(JobRow)
            .where(JobRow.id == job_id, JobRow.state == from_state)
            .values(state=to_state, updated_at=self._clock())
            .returning(JobRow)
        )
        moved_row = self._session.scalars(move_statement).one_or_none()
        if moved_row is None:
            current_row = self._load_row(job_id)
            message = f"This is not possible while the job is {current_row.state}."
            raise JobStateConflictError(message=message)
        return _job_from_row(moved_row)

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

    def save_part_assignment(self, *, job_id: JobId, part_assignment: PartAssignment) -> None:
        """Store which part every staff of the job's sheet belongs to, replacing an earlier one."""
        row = self._load_row(job_id)
        row.part_assignment_json = stored_json_from_part_assignment(part_assignment)
        self._session.flush()

    def get_part_assignment(self, job_id: JobId) -> PartAssignment | None:
        """The stored part assignment of a job, or None if none was stored."""
        stored_json = self._load_row(job_id).part_assignment_json
        if stored_json is None:
            return None
        return part_assignment_from_stored_json(stored_json)

    def save_survey_key(self, *, job_id: JobId, survey_key: str) -> None:
        """Link the job to the stored survey of its sheet, replacing an earlier link."""
        row = self._load_row(job_id)
        row.survey_key = survey_key
        self._session.flush()

    def get_survey_key(self, job_id: JobId) -> str | None:
        """The key of the job's stored survey, or None if the sheet has no survey."""
        return self._load_row(job_id).survey_key

    def get_check_parts_first(self, job_id: JobId) -> bool:
        """Whether the user asked to check the parts before the sheet is read."""
        return self._load_row(job_id).check_parts_first

    def claim_oldest_confirmed_job(self, *, read_overnight_values: frozenset[bool]) -> Job | None:
        """Move the oldest waiting job with a stored choice to `transcribing` and return it.

        Returns None if no waiting job has a choice. Claiming is one conditional `UPDATE`, as
        in `claim_oldest_uploaded_job`, limited to these `read_overnight` values.
        """
        oldest_confirmed_job_id = (
            select(JobRow.id)
            .join(ReadingChoiceRow, ReadingChoiceRow.job_id == JobRow.id)
            .where(
                JobRow.state == JobState.AWAITING_CHOICE,
                JobRow.read_overnight.in_(read_overnight_values),
            )
            .order_by(JobRow.created_at, JobRow.id)
            .limit(1)
            .scalar_subquery()
        )
        claim_statement = (
            update(JobRow)
            .where(JobRow.id == oldest_confirmed_job_id, JobRow.state == JobState.AWAITING_CHOICE)
            .values(state=JobState.TRANSCRIBING, updated_at=self._clock())
            .returning(JobRow)
        )
        claimed_row = self._session.scalars(claim_statement).one_or_none()
        if claimed_row is None:
            return None
        return _job_from_row(claimed_row)

    def claim_oldest_uploaded_job(self) -> Job | None:
        """Move the oldest `uploaded` job to `preparing` and return it; `None` if there is none.

        Claiming is one conditional `UPDATE`: it only changes a job that is still `uploaded`,
        so a job is never claimed twice. v1 runs one worker process (ADR 0002); a second one
        would also need a different crash recovery than `recover_interrupted_jobs`.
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

    def recover_interrupted_jobs(self, *, interrupted_states: frozenset[JobState]) -> JobRecovery:
        """Restart every job a crash left in one of `interrupted_states`, up to the limit.

        Run when the worker starts, when any running job was interrupted. It goes back to
        `uploaded` (an overnight reading to waiting) and its recovery count goes up, until it
        reaches its limit and fails, so a job that crashes the worker does not loop forever.
        `interrupted_states` are among `preparing`, `surveying` and `transcribing`.
        """
        _require_running_states(interrupted_states)
        # First: the two steps below would otherwise take these rows too.
        overnight_rows = self._return_overnight_reads_to_waiting()
        failed_rows = self._fail_jobs_at_the_recovery_limit(interrupted_states)
        restarted_rows = self._return_jobs_to_uploaded(interrupted_states)
        return JobRecovery(
            restarted_jobs=_jobs_oldest_first((*overnight_rows, *restarted_rows)),
            failed_jobs=_jobs_oldest_first(failed_rows),
        )

    def _return_overnight_reads_to_waiting(self) -> Sequence[JobRow]:
        """Put cut off overnight readings back in line, up to their own limit."""
        statement = (
            update(JobRow)
            .where(
                JobRow.state == JobState.TRANSCRIBING,
                JobRow.read_overnight,
                JobRow.id.in_(select(ReadingChoiceRow.job_id)),
                JobRow.recovery_count < MAXIMUM_OVERNIGHT_READ_RECOVERIES,
            )
            .values(
                state=JobState.AWAITING_CHOICE,
                recovery_count=JobRow.recovery_count + 1,
                updated_at=self._clock(),
            )
            .returning(JobRow)
        )
        return self._session.scalars(statement).all()

    def _fail_jobs_at_the_recovery_limit(
        self, interrupted_states: frozenset[JobState]
    ) -> Sequence[JobRow]:
        """Fail the interrupted jobs that reached their recovery limit."""
        fail_statement = (
            update(JobRow)
            .where(
                JobRow.state.in_(interrupted_states),
                JobRow.recovery_count >= MAXIMUM_JOB_RECOVERIES,
            )
            .values(
                state=JobState.FAILED,
                failure_reason=JobFailureReason.INTERNAL_ERROR,
                updated_at=self._clock(),
            )
            .returning(JobRow)
        )
        return self._session.scalars(fail_statement).all()

    def _return_jobs_to_uploaded(self, interrupted_states: frozenset[JobState]) -> Sequence[JobRow]:
        """Move the remaining interrupted jobs back to `uploaded`, counting the recovery."""
        return_statement = (
            update(JobRow)
            .where(JobRow.state.in_(interrupted_states))
            .values(
                state=JobState.UPLOADED,
                recovery_count=JobRow.recovery_count + 1,
                updated_at=self._clock(),
            )
            .returning(JobRow)
        )
        return self._session.scalars(return_statement).all()

    def _load_row(self, job_id: JobId) -> JobRow:
        """The row of the job with `job_id`, or raise `JobNotFoundError`."""
        row = self._session.get(JobRow, job_id)
        if row is None:
            raise JobNotFoundError(message=f"No job with id {job_id}.")
        return row


def _require_running_states(states: frozenset[JobState]) -> None:
    """Raise `ValueError` unless every state in `states` is one a worker runs a job in."""
    other_states = states - RUNNING_JOB_STATES
    if other_states:
        message = f"only running states can be interrupted, got {sorted(other_states)}"
        raise ValueError(message)


def _jobs_oldest_first(rows: Sequence[JobRow]) -> tuple[Job, ...]:
    """The jobs of `rows`, the oldest first, so logs and results have a stable order."""
    sorted_rows = sorted(rows, key=lambda row: (row.created_at, row.id))
    return tuple(_job_from_row(row) for row in sorted_rows)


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
        recovery_count=row.recovery_count,
        created_at=row.created_at,
        updated_at=row.updated_at,
        coloured_note_count=row.coloured_note_count,
    )

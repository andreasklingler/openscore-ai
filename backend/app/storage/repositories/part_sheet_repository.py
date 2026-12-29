"""Load and save the part sheets of jobs, their page images and what was read from them."""

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    MAXIMUM_JOB_RECOVERIES,
    JobFailureReason,
    JobId,
    JobNotFoundError,
    JobState,
    JobStateConflictError,
    require_sha256_hex,
)
from app.domain.jobs.part_sheet import (
    PartSheet,
    PartSheetCheckState,
    PartSheetKey,
    PartSheetNotFoundError,
    PartSheetState,
    ScanPlacementConflictError,
)
from app.domain.jobs.score_versions import ScoreVersion
from app.domain.score.basics.element_id import ElementId
from app.domain.score.model.score import Score
from app.domain.shared.validation import InvalidDomainValueError
from app.storage.engine.job_deletion import JobFiles
from app.storage.engine.tables import JobRow, PartSheetPageRow, PartSheetRow
from app.storage.formats.stored_score import stored_score_from_json
from app.storage.formats.stored_score_conversion import stored_score_from_score
from app.storage.formats.stored_score_loading import score_from_stored_score
from app.storage.repositories.job_repository import Clock, utc_now

JOB_STATES_WITH_A_SCORE = (JobState.READY_FOR_REVIEW, JobState.RETRYING_PAGE)


@dataclass(frozen=True, slots=True, kw_only=True)
class NewPartSheet:
    """What is known about a part sheet when its PDF is uploaded."""

    job_id: JobId
    upload_file_name: str
    pdf_sha256: str

    def __post_init__(self) -> None:
        """Check the PDF hash, so no invalid part sheet reaches the database."""
        require_sha256_hex(field_name="pdf_sha256", value=self.pdf_sha256)


@dataclass(frozen=True, slots=True, kw_only=True)
class PartSheetRecovery:
    """What crash recovery did with the interrupted part sheets."""

    requeued: tuple[PartSheet, ...]
    failed: tuple[PartSheet, ...]


class PartSheetRepository:
    """Creates, reads and changes part sheets. Flushes, but never commits: the caller does."""

    def __init__(self, *, session: Session, clock: Clock = utc_now) -> None:
        """Use `session` for every query and `clock` for created and updated times."""
        self._session = session
        self._clock = clock

    def add_part_sheet(self, new_part_sheet: NewPartSheet) -> PartSheet:
        """Save a part sheet in state `uploaded` under the job's next source number.

        Raises:
            JobNotFoundError: If there is no job with the sheet's `job_id`.
        """
        now = self._clock()
        row = PartSheetRow(
            job_id=new_part_sheet.job_id,
            source_number=self._take_source_number(new_part_sheet.job_id),
            upload_file_name=new_part_sheet.upload_file_name,
            pdf_sha256=new_part_sheet.pdf_sha256,
            state=PartSheetState.UPLOADED,
            failure_reason=None,
            page_count=None,
            matched_part_id=None,
            recovery_count=0,
            created_at=now,
            updated_at=now,
        )
        self._session.add(row)
        self._session.flush()
        return _part_sheet_from_row(row)

    def list_part_sheets(self, job_id: JobId) -> tuple[PartSheet, ...]:
        """The job's part sheets in upload order."""
        query = (
            select(PartSheetRow)
            .where(PartSheetRow.job_id == job_id)
            .order_by(PartSheetRow.source_number)
        )
        return tuple(_part_sheet_from_row(row) for row in self._session.scalars(query))

    def get_part_sheet(self, key: PartSheetKey) -> PartSheet:
        """Return the part sheet, or raise `PartSheetNotFoundError`."""
        return _part_sheet_from_row(self._load_row(key))

    def claim_oldest_uploaded(self) -> PartSheet | None:
        """Move the oldest uploaded part sheet of a job that has its score to `reading`.

        A sheet waits until its job was read: its tokens count on the job, and the score must
        not find its budget used up by part sheets. One conditional `UPDATE`, so a sheet removed
        meanwhile is not claimed. Returns None if
        no sheet waits.
        """
        query = (
            select(PartSheetRow.job_id, PartSheetRow.source_number)
            .join(JobRow, JobRow.id == PartSheetRow.job_id)
            .where(
                PartSheetRow.state == PartSheetState.UPLOADED,
                JobRow.state.in_(JOB_STATES_WITH_A_SCORE),
            )
            .order_by(PartSheetRow.created_at, PartSheetRow.job_id, PartSheetRow.source_number)
            .limit(1)
        )
        waiting = self._session.execute(query).one_or_none()
        if waiting is None:
            return None
        claim_statement = (
            update(PartSheetRow)
            .where(
                PartSheetRow.job_id == waiting.job_id,
                PartSheetRow.source_number == waiting.source_number,
                PartSheetRow.state == PartSheetState.UPLOADED,
            )
            .values(state=PartSheetState.READING, updated_at=self._clock())
            .returning(PartSheetRow)
        )
        claimed_row = self._session.scalars(claim_statement).one_or_none()
        if claimed_row is None:
            return None
        return _part_sheet_from_row(claimed_row)

    def mark_failed(self, *, key: PartSheetKey, failure_reason: JobFailureReason) -> PartSheet:
        """Move the part sheet to `failed` and keep why."""
        row = self._load_row(key)
        row.state = PartSheetState.FAILED
        row.failure_reason = failure_reason
        row.updated_at = self._clock()
        self._session.flush()
        return _part_sheet_from_row(row)

    def recover_interrupted(self) -> PartSheetRecovery:
        """Queue again every sheet a crash left in `reading`, up to the recovery limit.

        A sheet at the limit fails with `internal_error`, so one that keeps crashing the worker
        does not loop forever.
        """
        interrupted = PartSheetRow.state == PartSheetState.READING
        fail_statement = (
            update(PartSheetRow)
            .where(interrupted, PartSheetRow.recovery_count >= MAXIMUM_JOB_RECOVERIES)
            .values(
                state=PartSheetState.FAILED,
                failure_reason=JobFailureReason.INTERNAL_ERROR,
                updated_at=self._clock(),
            )
        )
        failed = self._session.scalars(fail_statement.returning(PartSheetRow)).all()
        requeue_statement = (
            update(PartSheetRow)
            .where(interrupted)
            .values(
                state=PartSheetState.UPLOADED,
                recovery_count=PartSheetRow.recovery_count + 1,
                updated_at=self._clock(),
            )
        )
        requeued = self._session.scalars(requeue_statement.returning(PartSheetRow)).all()
        return PartSheetRecovery(
            requeued=tuple(_part_sheet_from_row(row) for row in requeued),
            failed=tuple(_part_sheet_from_row(row) for row in failed),
        )

    def set_check_state(
        self, *, key: PartSheetKey, check_state: PartSheetCheckState | None
    ) -> None:
        """Ask for the AI's check of the sheet with `WAITING`, or drop it with None."""
        row = self._load_row(key)
        row.check_state = check_state
        # Reading is over by now; a new check gets its own tries after a crash.
        row.recovery_count = 0
        row.updated_at = self._clock()
        self._session.flush()

    def claim_oldest_waiting_check(self) -> PartSheet | None:
        """Move the oldest waiting check of a job under review to `checking`.

        One conditional `UPDATE`, so a sheet removed or matched anew meanwhile is not claimed.
        Returns None if no check waits.
        """
        query = (
            select(PartSheetRow.job_id, PartSheetRow.source_number)
            .join(JobRow, JobRow.id == PartSheetRow.job_id)
            .where(
                PartSheetRow.check_state == PartSheetCheckState.WAITING,
                JobRow.state == JobState.READY_FOR_REVIEW,
            )
            .order_by(PartSheetRow.updated_at, PartSheetRow.job_id, PartSheetRow.source_number)
            .limit(1)
        )
        waiting = self._session.execute(query).one_or_none()
        if waiting is None:
            return None
        claim_statement = (
            update(PartSheetRow)
            .where(
                PartSheetRow.job_id == waiting.job_id,
                PartSheetRow.source_number == waiting.source_number,
                PartSheetRow.check_state == PartSheetCheckState.WAITING,
            )
            .values(check_state=PartSheetCheckState.CHECKING, updated_at=self._clock())
            .returning(PartSheetRow)
        )
        claimed_row = self._session.scalars(claim_statement).one_or_none()
        if claimed_row is None:
            return None
        return _part_sheet_from_row(claimed_row)

    def finish_check(self, claimed: PartSheet) -> bool:
        """End a claimed check; False if the sheet was removed or matched anew meanwhile."""
        statement = (
            update(PartSheetRow)
            .where(
                PartSheetRow.job_id == claimed.job_id,
                PartSheetRow.source_number == claimed.source_number,
                PartSheetRow.check_state == PartSheetCheckState.CHECKING,
                PartSheetRow.matched_part_id == claimed.matched_part_id,
            )
            .values(check_state=None, updated_at=self._clock())
            .returning(PartSheetRow.source_number)
        )
        return self._session.scalars(statement).one_or_none() is not None

    def recover_interrupted_checks(self) -> None:
        """Queue again every check a crash interrupted; one at the recovery limit is dropped."""
        interrupted = PartSheetRow.check_state == PartSheetCheckState.CHECKING
        drop_statement = (
            update(PartSheetRow)
            .where(interrupted, PartSheetRow.recovery_count >= MAXIMUM_JOB_RECOVERIES)
            .values(check_state=None, updated_at=self._clock())
        )
        self._session.execute(drop_statement)
        requeue_statement = (
            update(PartSheetRow)
            .where(interrupted)
            .values(
                check_state=PartSheetCheckState.WAITING,
                recovery_count=PartSheetRow.recovery_count + 1,
                updated_at=self._clock(),
            )
        )
        self._session.execute(requeue_statement)

    def set_merged_version(self, *, key: PartSheetKey, merged_version: ScoreVersion | None) -> None:
        """Store which score version put the sheet's pages into the score, None for not in it."""
        row = self._load_row(key)
        row.merged_version = merged_version
        row.updated_at = self._clock()
        self._session.flush()

    def lock(self, key: PartSheetKey) -> None:
        """Take the database write lock, so files saved next cannot be removed as unused."""
        self._load_row(key).updated_at = self._clock()
        self._session.flush()

    def save_page_images(self, *, key: PartSheetKey, image_hashes: Sequence[str]) -> None:
        """Store the images of the sheet's pages, in page order, replacing earlier ones."""
        row = self._load_row(key)
        self._delete_page_rows(key)
        for page_number, image_sha256 in enumerate(image_hashes, start=1):
            require_sha256_hex(field_name="image_sha256", value=image_sha256)
            page_row = PartSheetPageRow(
                job_id=key.job_id,
                source_number=key.source_number,
                page_number=page_number,
                image_sha256=image_sha256,
            )
            self._session.add(page_row)
        row.page_count = len(image_hashes)
        row.updated_at = self._clock()
        self._session.flush()

    def list_page_image_hashes(self, key: PartSheetKey) -> tuple[str, ...]:
        """The image hashes of the sheet's prepared pages, in page order."""
        query = (
            select(PartSheetPageRow.image_sha256)
            .where(
                PartSheetPageRow.job_id == key.job_id,
                PartSheetPageRow.source_number == key.source_number,
            )
            .order_by(PartSheetPageRow.page_number)
        )
        return tuple(self._session.scalars(query))

    def save_read_score(self, *, key: PartSheetKey, score: Score) -> PartSheet:
        """Store what was read from the sheet and move it to `read`.

        Raises:
            InvalidDomainValueError: If the score is not marked as this source's, see
                `app.domain.score.model.source_scores.score_as_source`.
        """
        row = self._load_row(key)
        _require_score_of_source(score=score, source_number=key.source_number)
        row.stored_score_json = stored_score_from_score(score).model_dump_json()
        row.state = PartSheetState.READ
        row.failure_reason = None
        row.updated_at = self._clock()
        self._session.flush()
        return _part_sheet_from_row(row)

    def get_read_score(self, key: PartSheetKey) -> Score | None:
        """What was read from the sheet, or None if it was not read."""
        stored_json = self._load_row(key).stored_score_json
        if stored_json is None:
            return None
        return score_from_stored_score(stored_score_from_json(stored_json))

    def set_matched_part(self, *, key: PartSheetKey, part_id: ElementId | None) -> PartSheet:
        """Store which part of the score the sheet is, or None for not confirmed."""
        row = self._load_row(key)
        row.matched_part_id = part_id
        row.updated_at = self._clock()
        self._session.flush()
        return _part_sheet_from_row(row)

    def delete_part_sheet(self, key: PartSheetKey) -> JobFiles:
        """Remove the part sheet and its page rows, and return the files it used.

        Raises:
            PartSheetNotFoundError: If the job has no such part sheet.
            JobStateConflictError: If the worker is reading it.
        """
        # A write first, so the worker cannot start reading the sheet until the commit.
        lock_statement = (
            update(PartSheetRow)
            .where(
                PartSheetRow.job_id == key.job_id,
                PartSheetRow.source_number == key.source_number,
                PartSheetRow.state != PartSheetState.READING,
            )
            .values(state=PartSheetRow.state)
            .returning(PartSheetRow.source_number)
        )
        is_locked = self._session.scalars(lock_statement).one_or_none() is not None
        row = self._load_row(key)
        if not is_locked:
            message = "This is not possible while the part sheet is being read."
            raise JobStateConflictError(message=message)
        if row.merged_version is not None:
            message = "Take the scan out of the score before removing it."
            raise ScanPlacementConflictError(message=message)
        # Collected after the lock, so the worker cannot add a page image in between.
        job_files = JobFiles(
            pdf_hashes=frozenset({row.pdf_sha256}),
            page_image_hashes=frozenset(self.list_page_image_hashes(key)),
        )
        self._delete_page_rows(key)
        self._session.delete(row)
        self._session.flush()
        return job_files

    def _delete_page_rows(self, key: PartSheetKey) -> None:
        delete_statement = delete(PartSheetPageRow).where(
            PartSheetPageRow.job_id == key.job_id,
            PartSheetPageRow.source_number == key.source_number,
        )
        self._session.execute(delete_statement)

    def _take_source_number(self, job_id: JobId) -> int:
        """Count the job's source number up in the database itself, so two uploads differ."""
        statement = (
            update(JobRow)
            .where(JobRow.id == job_id)
            .values(last_source_number=JobRow.last_source_number + 1)
            .returning(JobRow.last_source_number)
        )
        source_number = self._session.scalars(statement).one_or_none()
        if source_number is None:
            raise JobNotFoundError(message=f"No job with id {job_id}.")
        return source_number

    def _load_row(self, key: PartSheetKey) -> PartSheetRow:
        row = self._session.get(PartSheetRow, (key.job_id, key.source_number))
        if row is None:
            message = f"Job {key.job_id} has no part sheet {key.source_number}."
            raise PartSheetNotFoundError(message=message)
        return row


def _require_score_of_source(*, score: Score, source_number: int) -> None:
    """An unmarked score would share ids with the full score and nothing would notice."""
    sources = {
        measure.provenance.source_number for part in score.parts for measure in part.measures
    }
    if sources != {source_number}:
        message = f"expected a score of source {source_number}, got {sorted(sources)}"
        raise InvalidDomainValueError(message)


def _part_sheet_from_row(row: PartSheetRow) -> PartSheet:
    """Turn a `part_sheets` row into a `PartSheet`, checking its invariants on the way."""
    matched_part_id = row.matched_part_id
    return PartSheet(
        job_id=JobId(row.job_id),
        source_number=row.source_number,
        upload_file_name=row.upload_file_name,
        pdf_sha256=row.pdf_sha256,
        state=row.state,
        failure_reason=row.failure_reason,
        page_count=row.page_count,
        matched_part_id=None if matched_part_id is None else ElementId(matched_part_id),
        recovery_count=row.recovery_count,
        created_at=row.created_at,
        updated_at=row.updated_at,
        check_state=row.check_state,
        merged_version=None if row.merged_version is None else ScoreVersion(row.merged_version),
    )

"""Load and save the versions of a job's score in the `score_versions` table.

Saving is conditional on the current version (an optimistic lock): a new version names the
version it was based on, and the save fails if that is no longer the current one. The
repository flushes but never commits, so the caller can save a version together with other
changes (the review decision, the job state) in one transaction.
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.jobs.job import JobId, JobNotFoundError
from app.domain.jobs.score_versions import (
    FIRST_SCORE_VERSION,
    SavedScoreVersion,
    ScoreChangeCause,
    ScoreVersion,
    ScoreVersionConflictError,
    ScoreVersionNotFoundError,
    next_score_version,
)
from app.domain.score.model.score import Score
from app.storage.engine.tables import JobRow, ScoreVersionRow
from app.storage.formats.stored_score import CURRENT_SCORE_FORMAT_VERSION, stored_score_from_json
from app.storage.formats.stored_score_conversion import stored_score_from_score
from app.storage.formats.stored_score_loading import score_from_stored_score
from app.storage.repositories.job_repository import Clock, utc_now


class ScoreVersionRepository:
    """Saves and reads score versions. Flushes, but never commits: the caller does.

    When a save raises `ScoreVersionConflictError`, the caller must roll back the session,
    because the failed insert may have ended its transaction.
    """

    def __init__(self, *, session: Session, clock: Clock = utc_now) -> None:
        """Use `session` for every query and `clock` for the created time of new versions."""
        self._session = session
        self._clock = clock

    def save_first_version(self, *, job_id: JobId, score: Score) -> SavedScoreVersion:
        """Save the assembled score as version 1 of the job.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            ScoreVersionConflictError: If the job already has a version.
        """
        self._require_job_exists(job_id)
        current_version = self.get_current_version_number(job_id)
        if current_version is not None:
            message = f"Job {job_id} already has score version {current_version}."
            raise ScoreVersionConflictError(message=message)
        return self._insert_version(job_id=job_id, version=FIRST_SCORE_VERSION, score=score)

    def save_next_version(
        self, *, job_id: JobId, score: Score, based_on_version: ScoreVersion
    ) -> SavedScoreVersion:
        """Save `score` as the version after `based_on_version`, if that is still the current one.

        Args:
            job_id: The job whose score changed.
            score: The new score, e.g. with an accepted fix applied.
            based_on_version: The version the change was made on.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            ScoreVersionConflictError: If `based_on_version` is not the job's current version,
                or another save of the next version won the race.
        """
        self._require_job_exists(job_id)
        current_version = self.get_current_version_number(job_id)
        if current_version != based_on_version:
            message = (
                f"Score version {based_on_version} of job {job_id} is not the current one "
                f"({current_version})."
            )
            raise ScoreVersionConflictError(message=message)
        version = next_score_version(based_on_version)
        return self._insert_version(job_id=job_id, version=version, score=score)

    def record_cause(self, *, saved: SavedScoreVersion, cause: ScoreChangeCause) -> None:
        """Note why the just saved version was made."""
        row = self._session.get_one(ScoreVersionRow, (saved.job_id, saved.version))
        row.cause = cause
        self._session.flush()

    def has_version_of_cause(self, *, job_id: JobId, cause: ScoreChangeCause) -> bool:
        """Whether any version of the job was saved for this cause."""
        query = (
            select(ScoreVersionRow.version)
            .where(ScoreVersionRow.job_id == job_id, ScoreVersionRow.cause == cause)
            .limit(1)
        )
        return self._session.scalar(query) is not None

    def list_latest_versions(self, *, job_id: JobId, limit: int) -> tuple[SavedScoreVersion, ...]:
        """The job's last `limit` versions, oldest first."""
        query = (
            select(ScoreVersionRow)
            .where(ScoreVersionRow.job_id == job_id)
            .order_by(ScoreVersionRow.version.desc())
            .limit(limit)
        )
        rows = self._session.scalars(query).all()
        return tuple(_saved_version_from_row(row) for row in reversed(rows))

    def get_current_version(self, job_id: JobId) -> SavedScoreVersion:
        """Return the job's latest score version.

        An unknown job also has no score version; callers check the job (and its state) first.

        Raises:
            ScoreVersionNotFoundError: If the job has no score version yet.
            UnsupportedScoreFormatError: If the stored JSON has another format version.
            pydantic.ValidationError: If the stored JSON does not match `StoredScore`.
            InvalidDomainValueError: If the stored score breaks an invariant of the score model.
        """
        query = (
            select(ScoreVersionRow)
            .where(ScoreVersionRow.job_id == job_id)
            .order_by(ScoreVersionRow.version.desc())
            .limit(1)
        )
        row = self._session.scalars(query).one_or_none()
        if row is None:
            raise ScoreVersionNotFoundError(message=f"Job {job_id} has no score yet.")
        return _saved_version_from_row(row)

    def get_version(self, *, job_id: JobId, version: ScoreVersion) -> SavedScoreVersion:
        """Return one score version of the job.

        Raises:
            ScoreVersionNotFoundError: If the job has no such version.
            UnsupportedScoreFormatError: If the stored JSON has another format version.
            pydantic.ValidationError: If the stored JSON does not match `StoredScore`.
            InvalidDomainValueError: If the stored score breaks an invariant of the score model.
        """
        row = self._session.get(ScoreVersionRow, (job_id, version))
        if row is None:
            message = f"Job {job_id} has no score version {version}."
            raise ScoreVersionNotFoundError(message=message)
        return _saved_version_from_row(row)

    def get_last_saved_at(self, job_id: JobId) -> datetime | None:
        """When the current score version was saved; None for a job without a score."""
        query = (
            select(ScoreVersionRow.created_at)
            .where(ScoreVersionRow.job_id == job_id)
            .order_by(ScoreVersionRow.version.desc())
            .limit(1)
        )
        return self._session.scalar(query)

    def get_current_version_number(self, job_id: JobId) -> ScoreVersion | None:
        """Return the job's highest version number, or `None` if it has no version yet.

        Reads only the number, not the score JSON.
        """
        query = (
            select(ScoreVersionRow.version)
            .where(ScoreVersionRow.job_id == job_id)
            .order_by(ScoreVersionRow.version.desc())
            .limit(1)
        )
        highest_version = self._session.scalars(query).one_or_none()
        if highest_version is None:
            return None
        return ScoreVersion(highest_version)

    def _require_job_exists(self, job_id: JobId) -> None:
        """Raise `JobNotFoundError` unless the job exists.

        Checked before inserting, so a failed insert can only mean a lost race.
        """
        if self._session.get(JobRow, job_id) is None:
            raise JobNotFoundError(message=f"No job with id {job_id}.")

    def _insert_version(
        self, *, job_id: JobId, version: ScoreVersion, score: Score
    ) -> SavedScoreVersion:
        """Insert the row; a second row for the same job and version is a lost race.

        The job was checked just before, and jobs are never deleted in v1, so the only
        `IntegrityError` the insert can meet is the (job, version) primary key.
        """
        stored_score = stored_score_from_score(score)
        row = ScoreVersionRow(
            job_id=job_id,
            version=version,
            score_format_version=CURRENT_SCORE_FORMAT_VERSION,
            stored_score_json=stored_score.model_dump_json(),
            created_at=self._clock(),
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as error:
            message = f"Another save created score version {version} of job {job_id} first."
            raise ScoreVersionConflictError(message=message) from error
        return SavedScoreVersion(
            job_id=job_id, version=version, score=score, created_at=row.created_at
        )


def _saved_version_from_row(row: ScoreVersionRow) -> SavedScoreVersion:
    """Turn a `score_versions` row into a `SavedScoreVersion`, validating the stored JSON."""
    stored_score = stored_score_from_json(row.stored_score_json)
    score = score_from_stored_score(stored_score)
    return SavedScoreVersion(
        job_id=JobId(row.job_id),
        version=ScoreVersion(row.version),
        score=score,
        created_at=row.created_at,
        cause=row.cause,
    )

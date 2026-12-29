"""Versions of a job's score: every change, such as a fix or an added scan, saves a new one.

Old versions are kept, so the review can show any version and the export uses the latest.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from http import HTTPStatus
from typing import NewType

from app.domain.jobs.job import JobId
from app.domain.score.model.score import Score
from app.domain.shared.errors import ErrorCode, OpenScoreError
from app.domain.shared.validation import require_at_least

ScoreVersion = NewType("ScoreVersion", int)
"""The number of a score version, counted per job from 1 without gaps."""

FIRST_SCORE_VERSION = ScoreVersion(1)
"""The version that assembly saves after the pages were read."""


def next_score_version(version: ScoreVersion) -> ScoreVersion:
    """Return the version that follows `version`, e.g. 2 after 1."""
    return ScoreVersion(version + 1)


class ScoreChangeCause(StrEnum):
    """Why a score version was saved, where the records of the review do not say it for good."""

    USER = "user"
    """The user changed or marked a note."""
    UNDO = "undo"
    """The user took a change back, which also removes its record."""
    PAGE_RETRY = "page_retry"
    """A page was read again."""
    SCAN = "scan"
    """An added scan was put into the score, or taken out of it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SavedScoreVersion:
    """One saved version of a job's score.

    Attributes:
        job_id: The job the score belongs to.
        version: The version number, from 1.
        score: The score as it was saved.
        created_at: When the version was saved, in UTC.
        cause: Why it was saved; `None` for the first reading and an accepted fix.
    """

    job_id: JobId
    version: ScoreVersion
    score: Score
    created_at: datetime
    cause: ScoreChangeCause | None = None

    def __post_init__(self) -> None:
        """Check that the version is counted from 1."""
        require_at_least(field_name="version", value=self.version, minimum=FIRST_SCORE_VERSION)


class ScoreVersionNotFoundError(OpenScoreError):
    """The job has no score version yet, or not the requested one."""

    error_code = ErrorCode.NOT_FOUND
    http_status = HTTPStatus.NOT_FOUND


class ScoreVersionConflictError(OpenScoreError):
    """A new version was based on a version that is no longer the current one.

    Raised when the user looked at an older version, or when another save won the race.
    """

    error_code = ErrorCode.SCORE_VERSION_CONFLICT
    http_status = HTTPStatus.CONFLICT

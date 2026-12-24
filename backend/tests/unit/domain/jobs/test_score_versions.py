from datetime import UTC, datetime
from http import HTTPStatus
from uuid import uuid4

import pytest

from app.domain.jobs.job import (
    JobId,
)
from app.domain.jobs.score_versions import (
    FIRST_SCORE_VERSION,
    SavedScoreVersion,
    ScoreVersion,
    ScoreVersionConflictError,
    ScoreVersionNotFoundError,
    next_score_version,
)
from app.domain.shared.errors import (
    ErrorCode,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from tests.support.sample_scores import smallest_score


def test_first_version_is_one() -> None:
    assert FIRST_SCORE_VERSION == 1


def test_next_version_is_one_higher() -> None:
    assert next_score_version(FIRST_SCORE_VERSION) == ScoreVersion(2)


def test_saved_version_below_one_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError):
        SavedScoreVersion(
            job_id=JobId(uuid4()),
            version=ScoreVersion(0),
            score=smallest_score(),
            created_at=datetime(2026, 12, 20, tzinfo=UTC),
        )


def test_conflict_answers_409_with_its_own_code() -> None:
    error = ScoreVersionConflictError(message="Version 3 is not the current one.")

    assert error.error_code is ErrorCode.SCORE_VERSION_CONFLICT
    assert error.http_status is HTTPStatus.CONFLICT


def test_missing_version_answers_404() -> None:
    error = ScoreVersionNotFoundError(message="Job has no score yet.")

    assert error.error_code is ErrorCode.NOT_FOUND
    assert error.http_status is HTTPStatus.NOT_FOUND

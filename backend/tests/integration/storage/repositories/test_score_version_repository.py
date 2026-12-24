from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    JobId,
    JobNotFoundError,
)
from app.domain.jobs.score_versions import (
    FIRST_SCORE_VERSION,
    ScoreVersion,
    ScoreVersionConflictError,
    ScoreVersionNotFoundError,
)
from app.storage.engine.tables import (
    ScoreVersionRow,
)
from app.storage.formats.stored_score import (
    CURRENT_SCORE_FORMAT_VERSION,
    UnsupportedScoreFormatError,
)
from app.storage.repositories.job_repository import (
    JobRepository,
    NewJob,
)
from app.storage.repositories.score_version_repository import (
    ScoreVersionRepository,
)
from tests.support.sample_scores import score_with_every_field, smallest_score

SAVED_AT = datetime(2026, 12, 20, 21, 0, tzinfo=UTC)
NEW_JOB = NewJob(upload_file_name="etude.pdf", pdf_sha256="a" * 64)


def fixed_clock() -> datetime:
    return SAVED_AT


@pytest.fixture
def job_id(session: Session) -> JobId:
    job = JobRepository(session=session).create_job(NEW_JOB)
    return job.id


@pytest.fixture
def repository(session: Session) -> ScoreVersionRepository:
    return ScoreVersionRepository(session=session, clock=fixed_clock)


def test_first_version_is_version_one(repository: ScoreVersionRepository, job_id: JobId) -> None:
    saved_version = repository.save_first_version(job_id=job_id, score=smallest_score())

    assert saved_version.version == FIRST_SCORE_VERSION
    assert saved_version.created_at == SAVED_AT


def test_saved_score_reads_back_equal_after_commit(
    session: Session, repository: ScoreVersionRepository, job_id: JobId
) -> None:
    score = score_with_every_field()
    repository.save_first_version(job_id=job_id, score=score)
    session.commit()
    session.expire_all()

    current_version = repository.get_current_version(job_id)

    assert current_version.score == score
    assert current_version.version == FIRST_SCORE_VERSION
    assert current_version.created_at == SAVED_AT


def test_row_records_the_score_format_version(
    session: Session, repository: ScoreVersionRepository, job_id: JobId
) -> None:
    repository.save_first_version(job_id=job_id, score=smallest_score())

    row = session.scalars(select(ScoreVersionRow)).one()

    assert row.score_format_version == CURRENT_SCORE_FORMAT_VERSION


def test_second_first_version_is_a_conflict(
    repository: ScoreVersionRepository, job_id: JobId
) -> None:
    repository.save_first_version(job_id=job_id, score=smallest_score())

    with pytest.raises(ScoreVersionConflictError):
        repository.save_first_version(job_id=job_id, score=smallest_score())


def test_next_version_follows_the_version_it_is_based_on(
    repository: ScoreVersionRepository, job_id: JobId
) -> None:
    repository.save_first_version(job_id=job_id, score=smallest_score())

    saved_version = repository.save_next_version(
        job_id=job_id, score=score_with_every_field(), based_on_version=FIRST_SCORE_VERSION
    )

    assert saved_version.version == ScoreVersion(2)
    assert repository.get_current_version(job_id).score == score_with_every_field()


def test_old_versions_are_kept(repository: ScoreVersionRepository, job_id: JobId) -> None:
    repository.save_first_version(job_id=job_id, score=smallest_score())
    repository.save_next_version(
        job_id=job_id, score=score_with_every_field(), based_on_version=FIRST_SCORE_VERSION
    )

    first_version = repository.get_version(job_id=job_id, version=FIRST_SCORE_VERSION)

    assert first_version.score == smallest_score()


def test_next_version_based_on_an_old_version_is_a_conflict(
    repository: ScoreVersionRepository, job_id: JobId
) -> None:
    repository.save_first_version(job_id=job_id, score=smallest_score())
    repository.save_next_version(
        job_id=job_id, score=smallest_score(), based_on_version=FIRST_SCORE_VERSION
    )

    with pytest.raises(ScoreVersionConflictError):
        repository.save_next_version(
            job_id=job_id, score=smallest_score(), based_on_version=FIRST_SCORE_VERSION
        )


def test_next_version_without_a_first_version_is_a_conflict(
    repository: ScoreVersionRepository, job_id: JobId
) -> None:
    with pytest.raises(ScoreVersionConflictError):
        repository.save_next_version(
            job_id=job_id, score=smallest_score(), based_on_version=FIRST_SCORE_VERSION
        )


def test_save_that_loses_the_race_for_a_version_is_a_conflict(
    session: Session, repository: ScoreVersionRepository, job_id: JobId
) -> None:
    repository.save_first_version(job_id=job_id, score=smallest_score())
    # Another save of version 2 is pending but not flushed yet, so the current-version check
    # still sees version 1, the way a concurrent writer would look.
    with session.no_autoflush:
        competing_row = ScoreVersionRow(
            job_id=job_id,
            version=2,
            score_format_version=CURRENT_SCORE_FORMAT_VERSION,
            stored_score_json="{}",
            created_at=SAVED_AT,
        )
        session.add(competing_row)

        with pytest.raises(ScoreVersionConflictError):
            repository.save_next_version(
                job_id=job_id, score=smallest_score(), based_on_version=FIRST_SCORE_VERSION
            )


def test_saving_for_an_unknown_job_is_rejected(repository: ScoreVersionRepository) -> None:
    with pytest.raises(JobNotFoundError):
        repository.save_first_version(job_id=JobId(uuid4()), score=smallest_score())


def test_job_without_versions_has_no_current_version(
    repository: ScoreVersionRepository, job_id: JobId
) -> None:
    with pytest.raises(ScoreVersionNotFoundError):
        repository.get_current_version(job_id)


def test_missing_version_is_not_found(repository: ScoreVersionRepository, job_id: JobId) -> None:
    repository.save_first_version(job_id=job_id, score=smallest_score())

    with pytest.raises(ScoreVersionNotFoundError):
        repository.get_version(job_id=job_id, version=ScoreVersion(2))


def test_versions_of_other_jobs_are_not_mixed_up(
    session: Session, repository: ScoreVersionRepository, job_id: JobId
) -> None:
    other_job = JobRepository(session=session).create_job(NEW_JOB)
    repository.save_first_version(job_id=job_id, score=smallest_score())
    repository.save_first_version(job_id=other_job.id, score=score_with_every_field())

    assert repository.get_current_version(job_id).score == smallest_score()
    assert repository.get_current_version(other_job.id).score == score_with_every_field()


def test_stored_json_in_an_unknown_format_is_not_read(
    session: Session, repository: ScoreVersionRepository, job_id: JobId
) -> None:
    future_row = ScoreVersionRow(
        job_id=job_id,
        version=1,
        score_format_version=3,
        stored_score_json='{"format_version": 3}',
        created_at=SAVED_AT,
    )
    session.add(future_row)
    session.flush()

    with pytest.raises(UnsupportedScoreFormatError):
        repository.get_current_version(job_id)


def test_current_version_number_of_a_job_without_versions_is_none(
    repository: ScoreVersionRepository, job_id: JobId
) -> None:
    assert repository.get_current_version_number(job_id) is None


def test_current_version_number_is_the_latest_saved_version(
    repository: ScoreVersionRepository, job_id: JobId
) -> None:
    repository.save_first_version(job_id=job_id, score=smallest_score())
    repository.save_next_version(
        job_id=job_id, score=smallest_score(), based_on_version=FIRST_SCORE_VERSION
    )

    assert repository.get_current_version_number(job_id) == ScoreVersion(2)

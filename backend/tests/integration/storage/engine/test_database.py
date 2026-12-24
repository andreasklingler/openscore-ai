from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    JobState,
    PageStatus,
)
from app.storage.engine.database import (
    create_database_engine,
)
from app.storage.engine.tables import (
    JobRow,
    PageRow,
    TableBase,
)

VIENNA_WINTER_TIME = timezone(timedelta(hours=1))


def job_row_created_at(*, created_at: datetime) -> JobRow:
    return JobRow(
        id=uuid4(),
        upload_file_name="etude.pdf",
        pdf_sha256="a" * 64,
        state=JobState.UPLOADED,
        page_count=None,
        tokens_used=0,
        created_at=created_at,
        updated_at=created_at,
    )


def test_migrations_create_exactly_the_schema_of_the_table_models(database_url: str) -> None:
    engine = create_database_engine(database_url)

    with engine.connect() as connection:
        migration_context = MigrationContext.configure(connection=connection)
        differences = compare_metadata(migration_context, TableBase.metadata)
    engine.dispose()

    assert differences == []


def test_page_of_an_unknown_job_is_rejected(session: Session) -> None:
    page_row = PageRow(
        job_id=uuid4(), page_number=1, image_sha256="b" * 64, status=PageStatus.PENDING
    )
    session.add(page_row)

    with pytest.raises(IntegrityError):
        session.flush()


def test_timestamps_are_stored_in_utc_and_read_back_aware(session: Session) -> None:
    created_at_in_vienna = datetime(2026, 12, 20, 18, 0, tzinfo=VIENNA_WINTER_TIME)
    job_row = job_row_created_at(created_at=created_at_in_vienna)
    session.add(job_row)
    session.commit()
    session.expire_all()

    stored_row = session.scalars(select(JobRow)).one()

    assert stored_row.created_at == datetime(2026, 12, 20, 17, 0, tzinfo=UTC)
    assert stored_row.created_at.tzinfo is UTC


def test_naive_timestamps_are_rejected(session: Session) -> None:
    naive_time = datetime(2026, 12, 20, 17, 0)
    job_row = job_row_created_at(created_at=naive_time)
    session.add(job_row)

    with pytest.raises(StatementError, match="time zone"):
        session.flush()


def test_sqlite_connections_use_write_ahead_logging(session: Session) -> None:
    journal_mode = session.execute(text("PRAGMA journal_mode")).scalar_one()

    assert journal_mode == "wal"


def test_database_rejects_a_state_that_is_not_a_job_state(session: Session) -> None:
    session.add(job_row_created_at(created_at=datetime(2026, 12, 20, 17, 0, tzinfo=UTC)))
    session.flush()

    with pytest.raises(IntegrityError):
        session.execute(text("UPDATE jobs SET state = 'lost'"))

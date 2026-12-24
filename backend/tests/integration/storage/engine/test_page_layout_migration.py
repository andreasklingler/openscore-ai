from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    JobId,
)
from app.storage.engine.database import (
    MIGRATIONS_DIRECTORY,
    create_database_engine,
)
from app.storage.repositories.page_repository import (
    PageKey,
    PageRepository,
)

REVISION_BEFORE_PAGE_LAYOUT = "0009"
REVISION_WITH_PAGE_LAYOUT = "0010"
# The repository reads every column of the current table, so reading a page needs all migrations.
LATEST_REVISION = "head"
OLD_JOB_ID = JobId(UUID("00000000-0000-4000-8000-000000000001"))


@pytest.fixture
def alembic_config(tmp_path: Path) -> Config:
    database_path = tmp_path / "migration.db"
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIRECTORY))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")
    return config


@pytest.fixture
def engine(alembic_config: Config) -> Iterator[Engine]:
    database_url = alembic_config.get_main_option("sqlalchemy.url")
    assert database_url is not None
    engine = create_database_engine(database_url)
    yield engine
    engine.dispose()


def insert_page_prepared_without_layout(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO jobs (id, upload_file_name, pdf_sha256, state, tokens_used,"
                " created_at, updated_at) VALUES (:job_id, 'etude.pdf', :pdf_sha256,"
                " 'ready_for_review', 0, '2026-12-21 10:00:00', '2026-12-21 10:00:00')"
            ),
            {"job_id": OLD_JOB_ID.hex, "pdf_sha256": "a" * 64},
        )
        connection.execute(
            text(
                "INSERT INTO pages (job_id, page_number, image_sha256, status)"
                " VALUES (:job_id, 1, :image_sha256, 'ok')"
            ),
            {"job_id": OLD_JOB_ID.hex, "image_sha256": "1" * 64},
        )


def test_upgrade_keeps_earlier_pages_without_a_layout(
    alembic_config: Config, engine: Engine
) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_BEFORE_PAGE_LAYOUT)
    insert_page_prepared_without_layout(engine)

    command.upgrade(config=alembic_config, revision=LATEST_REVISION)

    page = PageKey(job_id=OLD_JOB_ID, page_number=1)
    with Session(engine) as session:
        page_layout = PageRepository(session=session).get_page_layout(page)
    assert page_layout is None


def test_downgrade_removes_the_layout_and_keeps_the_pages(
    alembic_config: Config, engine: Engine
) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_BEFORE_PAGE_LAYOUT)
    insert_page_prepared_without_layout(engine)
    command.upgrade(config=alembic_config, revision=REVISION_WITH_PAGE_LAYOUT)

    command.downgrade(config=alembic_config, revision=REVISION_BEFORE_PAGE_LAYOUT)

    with engine.connect() as connection:
        page_count = connection.execute(text("SELECT COUNT(*) FROM pages")).scalar_one()
        column_names = [
            column_row[1] for column_row in connection.execute(text("PRAGMA table_info(pages)"))
        ]
    assert page_count == 1
    assert "page_layout_json" not in column_names

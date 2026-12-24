from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text

from app.storage.engine.database import (
    MIGRATIONS_DIRECTORY,
    create_database_engine,
)
from app.storage.repositories.stored_transcription_repository import (
    cache_key_text,
)
from tests.support.sample_transcriptions import sample_cache_key

REVISION_BEFORE_CALL_DURATION = "0008"
REVISION_WITH_CALL_DURATION = "0009"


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


def insert_transcription_stored_without_duration(engine: Engine) -> None:
    cache_key = sample_cache_key()
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO stored_transcriptions (cache_key, image_sha256, provider, model,"
                " temperature, prompt_version, schema_version, output_json, called_at,"
                " input_tokens, output_tokens) VALUES (:cache_key, :image_hash, :provider,"
                " :model, :temperature, :prompt_version, :schema_version, '{}',"
                " '2026-12-21 10:00:00', 100, 50)"
            ),
            {
                "cache_key": cache_key_text(cache_key),
                "image_hash": cache_key.image_hash.sha256_hex,
                "provider": cache_key.provider,
                "model": cache_key.model,
                "temperature": cache_key.temperature,
                "prompt_version": cache_key.prompt_version,
                "schema_version": cache_key.schema_version,
            },
        )


def stored_transcription_column_names(engine: Engine) -> list[str]:
    with engine.connect() as connection:
        return [
            column_row[1]
            for column_row in connection.execute(text("PRAGMA table_info(stored_transcriptions)"))
        ]


def test_upgrade_keeps_answers_stored_before_and_leaves_their_duration_unknown(
    alembic_config: Config, engine: Engine
) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_BEFORE_CALL_DURATION)
    insert_transcription_stored_without_duration(engine)

    command.upgrade(config=alembic_config, revision=REVISION_WITH_CALL_DURATION)

    # Raw SQL, not the repository: the repository maps the columns of the latest revision.
    with engine.connect() as connection:
        call_duration_seconds, input_tokens = connection.execute(
            text("SELECT call_duration_seconds, input_tokens FROM stored_transcriptions")
        ).one()
    assert call_duration_seconds is None
    assert input_tokens == 100


def test_downgrade_removes_the_duration_and_keeps_the_rows(
    alembic_config: Config, engine: Engine
) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_BEFORE_CALL_DURATION)
    insert_transcription_stored_without_duration(engine)
    command.upgrade(config=alembic_config, revision=REVISION_WITH_CALL_DURATION)

    command.downgrade(config=alembic_config, revision=REVISION_BEFORE_CALL_DURATION)

    with engine.connect() as connection:
        row_count = connection.execute(
            text("SELECT COUNT(*) FROM stored_transcriptions")
        ).scalar_one()
    assert row_count == 1
    assert "call_duration_seconds" not in stored_transcription_column_names(engine)

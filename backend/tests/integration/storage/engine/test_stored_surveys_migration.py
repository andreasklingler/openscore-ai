from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from app.storage.engine.database import (
    MIGRATIONS_DIRECTORY,
    create_database_engine,
)

REVISION_BEFORE_STORED_SURVEYS = "0010"
REVISION_WITH_STORED_SURVEYS = "0011"


def test_downgrade_removes_only_the_stored_surveys(tmp_path: Path) -> None:
    database_url = f"sqlite:///{(tmp_path / 'migration.db').as_posix()}"
    alembic_config = Config()
    alembic_config.set_main_option("script_location", str(MIGRATIONS_DIRECTORY))
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config=alembic_config, revision=REVISION_WITH_STORED_SURVEYS)

    command.downgrade(config=alembic_config, revision=REVISION_BEFORE_STORED_SURVEYS)

    engine = create_database_engine(database_url)
    table_names = inspect(engine).get_table_names()
    engine.dispose()
    assert "stored_surveys" not in table_names
    assert "stored_transcriptions" in table_names

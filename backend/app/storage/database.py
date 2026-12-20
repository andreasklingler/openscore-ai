"""Database engine, sessions and schema migrations.

Repositories never commit: the caller opens a session, uses one or more repositories and
commits once, so steps that belong together (for example saving a score version and changing
the job state) happen in one transaction.
"""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import ConnectionPoolEntry

MIGRATIONS_DIRECTORY = Path(__file__).parent / "migrations"
LATEST_MIGRATION = "head"


def create_database_engine(database_url: str) -> Engine:
    """Create the engine for `database_url`, with foreign keys enforced on SQLite.

    Args:
        database_url: A SQLAlchemy URL, e.g. `sqlite:///./openscore.db`.
    """
    engine = create_engine(database_url)
    if engine.dialect.name == "sqlite":
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create the factory that opens sessions on `engine`.

    Objects stay readable after a commit, because repositories turn rows into domain
    dataclasses before the caller commits.
    """
    return sessionmaker(bind=engine, expire_on_commit=False)


def upgrade_database_to_latest(database_url: str) -> None:
    """Apply every Alembic migration that the database at `database_url` lacks.

    Args:
        database_url: A SQLAlchemy URL, e.g. `sqlite:///./openscore.db`.
    """
    alembic_config = Config()
    alembic_config.set_main_option("script_location", str(MIGRATIONS_DIRECTORY))
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config=alembic_config, revision=LATEST_MIGRATION)


def _enable_sqlite_foreign_keys(
    dbapi_connection: DBAPIConnection, connection_record: ConnectionPoolEntry
) -> None:
    """Turn on foreign key checks, which SQLite leaves off for every new connection."""
    del connection_record  # required by the event signature, not needed here
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()

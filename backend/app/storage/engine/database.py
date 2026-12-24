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

MIGRATIONS_DIRECTORY = Path(__file__).parents[1] / "migrations"
LATEST_MIGRATION = "head"
SQLITE_BUSY_TIMEOUT_MILLISECONDS = 5000


def create_database_engine(database_url: str) -> Engine:
    """Create the engine for `database_url`; SQLite connections get foreign keys and WAL.

    Args:
        database_url: A SQLAlchemy URL, e.g. `sqlite:///./openscore.db`.
    """
    engine = create_engine(database_url)
    if engine.dialect.name == "sqlite":
        event.listen(target=engine, identifier="connect", fn=_configure_sqlite_connection)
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
    # Alembic's config uses ConfigParser interpolation, so a URL-encoded password (`%40`)
    # would break without doubling every `%`.
    escaped_database_url = database_url.replace("%", "%%")
    alembic_config.set_main_option("sqlalchemy.url", escaped_database_url)
    command.upgrade(config=alembic_config, revision=LATEST_MIGRATION)


def _configure_sqlite_connection(
    dbapi_connection: DBAPIConnection, connection_record: ConnectionPoolEntry
) -> None:
    """Set up each new SQLite connection for the API and the worker sharing one file.

    - Foreign key checks, which SQLite leaves off for every new connection.
    - Write-ahead logging, so readers (the API) are not blocked while the worker writes.
    - A busy timeout, so a second writer waits briefly instead of failing at once.
    """
    del connection_record  # required by the event signature, not needed here
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute(f"PRAGMA busy_timeout={SQLITE_BUSY_TIMEOUT_MILLISECONDS}")
    cursor.close()

"""Alembic entry point: runs the migrations against the configured database."""

from alembic import context
from sqlalchemy import create_engine

from app.core.config import (
    load_settings,
)
from app.storage.engine.tables import (
    TableBase,
)


def _database_url() -> str:
    """The URL passed by `upgrade_database_to_latest`, else the one from the app settings."""
    passed_url = context.config.get_main_option("sqlalchemy.url")
    if passed_url is not None:
        return passed_url
    return load_settings().database_url


def run_migrations() -> None:
    """Apply the migrations in one transaction on a fresh connection."""
    engine = create_engine(_database_url())
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=TableBase.metadata,
                render_as_batch=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run_migrations()

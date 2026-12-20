"""Application configuration, read from environment variables and an optional `.env` file.

This is the only place that reads the environment (see docs/conventions.md, section 3).
"""

from enum import StrEnum
from pathlib import Path

from pydantic import PositiveFloat, PositiveInt
from pydantic_settings import BaseSettings, SettingsConfigDict

ENVIRONMENT_VARIABLE_PREFIX = "OPENSCORE_"
# A SQLite file in the working directory; Docker points this into the data volume.
DEFAULT_DATABASE_URL = "sqlite:///./openscore.db"

# Relative paths are resolved against the working directory; Docker mounts a volume here.
DEFAULT_DATA_DIRECTORY = Path("data")

BYTES_PER_MEGABYTE = 1024 * 1024
# Upload limits are first guesses from the spec; they keep one job's AI cost bounded.
DEFAULT_MAX_UPLOAD_BYTES = 50 * BYTES_PER_MEGABYTE
DEFAULT_MAX_UPLOAD_PAGES = 50
# Readable for the AI, small enough to keep image tokens low (see docs/adr/0004).
DEFAULT_PAGE_RENDER_DPI = 200
DEFAULT_WORKER_POLL_INTERVAL_SECONDS = 2.0


class LogLevel(StrEnum):
    """Lowest severity of log records that are written."""

    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


class LogFormat(StrEnum):
    """How log records are written: readable text for development, JSON for production."""

    TEXT = "text"
    JSON = "json"


class AppSettings(BaseSettings):
    """All settings of the backend.

    Each field is read from the environment variable `OPENSCORE_<FIELD_NAME>`, for example
    `OPENSCORE_LOG_LEVEL`. Invalid values fail at startup instead of at first use.
    """

    model_config = SettingsConfigDict(
        env_prefix=ENVIRONMENT_VARIABLE_PREFIX,
        env_file=".env",
        extra="ignore",
        frozen=True,
    )

    log_level: LogLevel = LogLevel.INFO
    log_format: LogFormat = LogFormat.TEXT
    data_directory: Path = DEFAULT_DATA_DIRECTORY
    database_url: str = DEFAULT_DATABASE_URL
    max_upload_bytes: PositiveInt = DEFAULT_MAX_UPLOAD_BYTES
    max_upload_pages: PositiveInt = DEFAULT_MAX_UPLOAD_PAGES
    page_render_dpi: PositiveInt = DEFAULT_PAGE_RENDER_DPI
    worker_poll_interval_seconds: PositiveFloat = DEFAULT_WORKER_POLL_INTERVAL_SECONDS


def load_settings() -> AppSettings:
    """Read the settings from the environment and the `.env` file in the working directory."""
    return AppSettings()

"""Application configuration, read from environment variables and an optional `.env` file.

This is the only place that reads the environment (see docs/conventions.md, section 3).
"""

from enum import StrEnum
from pathlib import Path

from pydantic import Field, SecretStr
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
# Larger than A2 (16.5 x 23.4 in), the biggest usual sheet music paper. Bounds the memory of
# one rendered page: 24 in at 200 DPI is 4800 pixels per side, about 23 MB in grayscale.
DEFAULT_MAX_PAGE_SIDE_INCHES = 24.0

DEFAULT_MIDI_TEMPO = 100
"""Quarter notes per minute. v1 reads no tempo marks, so every MIDI file plays at this tempo."""

GENERAL_MIDI_ACOUSTIC_GRAND_PIANO = 0
"""General MIDI program numbers count from 0 in the file; 0 is the acoustic grand piano."""

HIGHEST_MIDI_PROGRAM = 127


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
    max_upload_bytes: int = Field(default=DEFAULT_MAX_UPLOAD_BYTES, gt=0)
    max_upload_pages: int = Field(default=DEFAULT_MAX_UPLOAD_PAGES, gt=0)
    page_render_dpi: int = Field(default=DEFAULT_PAGE_RENDER_DPI, gt=0)
    max_page_side_inches: float = Field(default=DEFAULT_MAX_PAGE_SIDE_INCHES, gt=0)
    worker_poll_interval_seconds: float = Field(default=DEFAULT_WORKER_POLL_INTERVAL_SECONDS, gt=0)
    # Optional so the API starts without a key; creating the LLM client fails without one.
    openai_api_key: SecretStr | None = None
    midi_tempo: int = Field(default=DEFAULT_MIDI_TEMPO, gt=0)
    midi_program: int = Field(
        default=GENERAL_MIDI_ACOUSTIC_GRAND_PIANO, ge=0, le=HIGHEST_MIDI_PROGRAM
    )


def load_settings() -> AppSettings:
    """Read the settings from the environment and the `.env` file in the working directory."""
    return AppSettings()

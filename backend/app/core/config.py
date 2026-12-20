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
    # Optional so the API starts without a key; creating the LLM client fails without one.
    openai_api_key: SecretStr | None = None
    midi_tempo: int = Field(default=DEFAULT_MIDI_TEMPO, gt=0)
    midi_program: int = Field(
        default=GENERAL_MIDI_ACOUSTIC_GRAND_PIANO, ge=0, le=HIGHEST_MIDI_PROGRAM
    )


def load_settings() -> AppSettings:
    """Read the settings from the environment and the `.env` file in the working directory."""
    return AppSettings()

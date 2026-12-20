"""Application configuration, read from environment variables and an optional `.env` file.

This is the only place that reads the environment (see docs/conventions.md, section 3).
"""

from enum import StrEnum
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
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

# The reader the AI research recommends (docs/spec/stages/3-transcription.md); the evaluation
# set decides the final choice.
DEFAULT_TRANSCRIPTION_MODEL = "gpt-6.2-sol"
# Extraction should be repeatable, so the model gets no room for variety.
DEFAULT_TRANSCRIPTION_TEMPERATURE = 0.0
HIGHEST_TEMPERATURE = 2.0
# A dense page is a few hundred events at about 60 tokens each, plus the reasoning tokens a
# reasoning model counts as output.
DEFAULT_TRANSCRIPTION_MAX_OUTPUT_TOKENS = 32_000
# Reading one page with reasoning can take minutes.
DEFAULT_TRANSCRIPTION_TIMEOUT_SECONDS = 300.0
DEFAULT_TRANSCRIPTION_MAX_ATTEMPTS = 3
DEFAULT_TRANSCRIPTION_RETRY_BASE_DELAY_SECONDS = 2.0
# About 25 pages at the limits above; roughly $5 at $10 per million output tokens.
DEFAULT_SHEET_TOKEN_LIMIT = 800_000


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

    transcription_model: str = Field(default=DEFAULT_TRANSCRIPTION_MODEL, min_length=1)
    # Empty (None) leaves the temperature out of the call, for models that reject it.
    transcription_temperature: float | None = Field(
        default=DEFAULT_TRANSCRIPTION_TEMPERATURE, ge=0, le=HIGHEST_TEMPERATURE
    )
    transcription_max_output_tokens: int = Field(
        default=DEFAULT_TRANSCRIPTION_MAX_OUTPUT_TOKENS, gt=0
    )
    transcription_timeout_seconds: float = Field(
        default=DEFAULT_TRANSCRIPTION_TIMEOUT_SECONDS, gt=0
    )
    # Attempts per page, the first one included: 3 means up to 2 retries.
    transcription_max_attempts: int = Field(default=DEFAULT_TRANSCRIPTION_MAX_ATTEMPTS, ge=1)
    # The wait before the first retry; it doubles before each further retry.
    transcription_retry_base_delay_seconds: float = Field(
        default=DEFAULT_TRANSCRIPTION_RETRY_BASE_DELAY_SECONDS, ge=0
    )
    # Tokens one sheet may use in total, failed attempts included.
    sheet_token_limit: int = Field(default=DEFAULT_SHEET_TOKEN_LIMIT, gt=0)

    @field_validator("transcription_temperature", mode="before")
    @classmethod
    def _read_empty_temperature_as_none(cls, value: object) -> object:
        """Read an empty `OPENSCORE_TRANSCRIPTION_TEMPERATURE` as "don't send a temperature"."""
        if value == "":
            return None
        return value


def load_settings() -> AppSettings:
    """Read the settings from the environment and the `.env` file in the working directory."""
    return AppSettings()

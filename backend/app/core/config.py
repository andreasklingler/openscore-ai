"""Application configuration, read from environment variables and an optional `.env` file.

This is the only place that reads the environment (see docs/conventions.md, section 3).
"""

from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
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

# The reader the AI research recommends (docs/spec/stages/3-transcription.md); the evaluation
# set decides the final choice.
DEFAULT_TRANSCRIPTION_MODEL = "gpt-6.2-sol"
# Not sent by default: the default reader, a reasoning model, rejects the parameter. For a model
# that accepts it, set 0 so extraction is repeatable (docs/conventions.md, LLM calls).
DEFAULT_TRANSCRIPTION_TEMPERATURE: float | None = None
HIGHEST_TEMPERATURE = 2.0
# The reasoning efforts the reader may be given. `app.llm.calls.client.ReasoningEffort` holds
# the same names; core cannot import llm, so the setting spells them out here.
type ReasoningEffortName = Literal["none", "minimal", "low", "medium", "high"]
# A dense page is a few hundred events at about 60 tokens each, plus the reasoning tokens a
# reasoning model counts as output. An orchestra page with 14 staves needed about 41,000.
DEFAULT_TRANSCRIPTION_MAX_OUTPUT_TOKENS = 100_000
# Reading one page with reasoning can take minutes; that orchestra page took 7.5.
DEFAULT_TRANSCRIPTION_TIMEOUT_SECONDS = 900.0
DEFAULT_TRANSCRIPTION_MAX_ATTEMPTS = 3
DEFAULT_TRANSCRIPTION_RETRY_BASE_DELAY_SECONDS = 2.0
# Three calls at once cut most of the waiting time of a sheet (docs/spec/roadmap/sheet-survey.md,
# speed and cost) while the overshoot of the sheet token limit stays small.
DEFAULT_TRANSCRIPTION_PARALLEL_PAGES = 3
# OpenAI's cheapest current model that takes images and structured output. Whether it surveys well
# enough is assumption A15 (docs/spec/roadmap/assumptions.md), checked on the evaluation set.
DEFAULT_SURVEY_MODEL = "gpt-6-luna"
# Not sent by default, as for the reader: reasoning models reject the parameter.
DEFAULT_SURVEY_TEMPERATURE: float | None = None
# Medium: at low effort, braced choir staves were often read as a piano.
DEFAULT_SURVEY_REASONING_EFFORT: ReasoningEffortName | None = "medium"
# About 100 tokens per staff, so even a full score fits, plus reasoning tokens.
DEFAULT_SURVEY_MAX_OUTPUT_TOKENS = 8_000
DEFAULT_SURVEY_TIMEOUT_SECONDS = 120.0
DEFAULT_SURVEY_MAX_ATTEMPTS = 3
DEFAULT_SURVEY_RETRY_BASE_DELAY_SECONDS = 2.0
# About 16 orchestra pages of 50,000 tokens each, or more of smaller pages; roughly $8 at
# $10 per million output tokens. A longer sheet needs a higher limit.
DEFAULT_SHEET_TOKEN_LIMIT = 800_000
# Enough for every attempt of reading one page at the limits above (3 x 100,000 output tokens
# plus the image and prompt), so a retry is not cut short; it keeps one retry's cost bounded.
DEFAULT_PAGE_RETRY_TOKEN_LIMIT = 330_000

# The rule check thresholds are first guesses, to be tuned on the evaluation set. They match the
# defaults of `RuleCheckSettings` in the domain, which the review service builds from these.
DEFAULT_REVIEW_LOW_CONFIDENCE_THRESHOLD = 0.6
DEFAULT_REVIEW_MAX_LEDGER_LINES = 5
DEFAULT_REVIEW_NOTE_HEAD_CHECK_ENABLED = True
DEFAULT_REVIEW_NOTE_HEAD_UNCLEAR_DISTANCE = 0.75
DEFAULT_REVIEW_NOTE_HEAD_WRONG_POSITION_DISTANCE = 0.75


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


TOKENS_PER_MILLION = 1_000_000


class ModelPrice(BaseModel):
    """What a model costs per million tokens, in US dollars, from the provider's price list.

    Output tokens include the reasoning tokens of a reasoning model, which are billed as output.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    input_usd_per_million_tokens: float = Field(ge=0)
    output_usd_per_million_tokens: float = Field(ge=0)

    def cost_usd(self, *, input_tokens: int, output_tokens: int) -> float:
        """What the tokens cost in US dollars at this price."""
        input_cost = input_tokens * self.input_usd_per_million_tokens / TOKENS_PER_MILLION
        output_cost = output_tokens * self.output_usd_per_million_tokens / TOKENS_PER_MILLION
        return input_cost + output_cost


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
    # The evaluation set, outside the repository (docs/spec/modules/evaluation.md). Only the
    # command-line evaluation reads it; unset, that command stops with a clear message.
    evaluation_directory: Path | None = None
    max_upload_bytes: int = Field(default=DEFAULT_MAX_UPLOAD_BYTES, gt=0)
    max_upload_pages: int = Field(default=DEFAULT_MAX_UPLOAD_PAGES, gt=0)
    page_render_dpi: int = Field(default=DEFAULT_PAGE_RENDER_DPI, gt=0)
    max_page_side_inches: float = Field(default=DEFAULT_MAX_PAGE_SIDE_INCHES, gt=0)
    worker_poll_interval_seconds: float = Field(default=DEFAULT_WORKER_POLL_INTERVAL_SECONDS, gt=0)
    # Offer to read a piece overnight, at the AI provider's cheaper delayed price. Off until a
    # paid test showed that a delayed answer arrives without being stored at the provider.
    overnight_reading_enabled: bool = False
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
    # How long a reasoning model thinks before answering: less is faster and cheaper, but may
    # read less carefully. Empty (None) leaves it out of the call, so the model's default applies.
    transcription_reasoning_effort: ReasoningEffortName | None = None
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
    # Also read dynamics, slurs, hairpins and other marks, in a second call per page. Off by
    # default, because it costs extra tokens and time.
    transcription_read_marks: bool = False
    # Also read the sung words, in a further call per page. Off by default until tested.
    transcription_read_lyrics: bool = False
    # Ask for the notes in the short answer format, which costs about a third and is about three
    # times as fast. False asks for the long format.
    transcription_short_answers: bool = False
    # Ask for marks and sung words in a short answer format too. False until a real test shows
    # it reads them no worse.
    transcription_short_marks_and_lyrics: bool = False
    # Tell the model to count the short lines of notes above and below the staff instead of
    # judging their distance from it.
    transcription_ledger_line_rule: bool = False
    # Render a scanned page at the scan's own resolution and have the model read the notes from
    # the image at full size. Reads notes better, for a few cents more per page.
    transcription_full_size_images: bool = False
    # Read the notes of a page with several systems one system at a time, all at once, which
    # takes about half as long and costs a little more. Each page then makes one call per system,
    # so more calls run at once than the number of parallel pages.
    transcription_read_by_system: bool = False
    # After reading, let the AI judge every doubtful bar and leave only what it is unsure of
    # to the user. Off by default, because it costs extra tokens and time.
    review_ai_solving_enabled: bool = False
    review_ai_reasoning_effort: ReasoningEffortName | None = "low"
    review_ai_parallel_bars: int = Field(default=5, ge=1)
    # Pages of one sheet read at once. The sheet token limit can be exceeded by this many calls.
    transcription_parallel_pages: int = Field(default=DEFAULT_TRANSCRIPTION_PARALLEL_PAGES, ge=1)

    # The sheet survey: one cheap call per sheet that finds out what is on it. Its settings work
    # like the transcription settings of the same name.
    survey_model: str = Field(default=DEFAULT_SURVEY_MODEL, min_length=1)
    survey_temperature: float | None = Field(
        default=DEFAULT_SURVEY_TEMPERATURE, ge=0, le=HIGHEST_TEMPERATURE
    )
    survey_reasoning_effort: ReasoningEffortName | None = DEFAULT_SURVEY_REASONING_EFFORT
    survey_max_output_tokens: int = Field(default=DEFAULT_SURVEY_MAX_OUTPUT_TOKENS, gt=0)
    survey_timeout_seconds: float = Field(default=DEFAULT_SURVEY_TIMEOUT_SECONDS, gt=0)
    survey_max_attempts: int = Field(default=DEFAULT_SURVEY_MAX_ATTEMPTS, ge=1)
    survey_retry_base_delay_seconds: float = Field(
        default=DEFAULT_SURVEY_RETRY_BASE_DELAY_SECONDS, ge=0
    )

    # Prices per model name, for the reading cost of a job and in the evaluation report. Prices
    # change, so nothing is assumed: a model without a price gets no cost. Set as JSON, e.g.
    # {"gpt-6.2-sol": {"input_usd_per_million_tokens": 2, "output_usd_per_million_tokens": 10}}.
    llm_model_prices: dict[str, ModelPrice] = Field(default_factory=dict[str, ModelPrice])
    # Tokens one sheet may use in total, failed attempts included.
    sheet_token_limit: int = Field(default=DEFAULT_SHEET_TOKEN_LIMIT, gt=0)
    # Tokens one page retry may use, failed attempts included. A retry has its own budget,
    # so a page that failed because the sheet budget ran out can still be read again.
    page_retry_token_limit: int = Field(default=DEFAULT_PAGE_RETRY_TOKEN_LIMIT, gt=0)

    # A note, rest or measure read with a confidence below this is reported as hard to read.
    review_low_confidence_threshold: float = Field(
        default=DEFAULT_REVIEW_LOW_CONFIDENCE_THRESHOLD, ge=0, le=1
    )
    # Notes needing more ledger lines than this are reported; instruments may use twice as many.
    review_max_ledger_lines: int = Field(default=DEFAULT_REVIEW_MAX_LEDGER_LINES, ge=0)
    # Flag notes that sound together but are printed further apart than this share of the
    # page width, e.g. 0.02. Empty switches the check off, until the AI's boxes are measured.
    review_alignment_tolerance: float | None = Field(default=None, gt=0, le=1)
    # Measure each note head on the page image and flag notes whose head sits elsewhere.
    review_note_head_check_enabled: bool = DEFAULT_REVIEW_NOTE_HEAD_CHECK_ENABLED
    # A head this many staff positions (lines and spaces) from its pitch's position is unclear.
    # The default equals the wrong position distance, so unclear heads are not flagged.
    review_note_head_unclear_distance: float = Field(
        default=DEFAULT_REVIEW_NOTE_HEAD_UNCLEAR_DISTANCE, gt=0
    )
    # A head this many staff positions from its pitch's position sits on another position.
    review_note_head_wrong_position_distance: float = Field(
        default=DEFAULT_REVIEW_NOTE_HEAD_WRONG_POSITION_DISTANCE, gt=0
    )

    @field_validator(
        "transcription_temperature",
        "transcription_reasoning_effort",
        "survey_temperature",
        "survey_reasoning_effort",
        "evaluation_directory",
        "review_alignment_tolerance",
        mode="before",
    )
    @classmethod
    def _read_empty_value_as_none(cls, value: object) -> object:
        """Read an empty value as "not set".

        For the temperatures and the reasoning efforts, that leaves them out of the call. For the
        evaluation directory, an empty path would otherwise mean the working directory.
        """
        if value == "":
            return None
        return value

    @field_validator("openai_api_key", mode="before")
    @classmethod
    def _read_empty_api_key_as_unset(cls, value: object) -> object:
        """Read an empty or blank `OPENSCORE_OPENAI_API_KEY` as "no key".

        `.env.example` ships the line empty, so a copied `.env` must behave like a missing key:
        the worker then starts with the stand-in client instead of failing in the OpenAI SDK.
        """
        if isinstance(value, str) and not value.strip():
            return None
        return value


def load_settings() -> AppSettings:
    """Read the settings from the environment and the `.env` file in the working directory."""
    return AppSettings()

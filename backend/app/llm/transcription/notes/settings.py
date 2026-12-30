"""The settings the transcription stage reads, taken from `AppSettings`."""

from dataclasses import dataclass

from app.core.config import AppSettings
from app.domain.shared.validation import require_at_least
from app.llm.calls.client import ReasoningEffort
from app.llm.calls.reasoning_effort import reasoning_effort_from_setting

MINIMUM_ATTEMPTS = 1


@dataclass(frozen=True, slots=True, kw_only=True)
class TranscriptionSettings:
    """Model, parameters and limits of reading one page.

    Attributes:
        model: The model name sent to the provider.
        temperature: The sampling temperature, 0 for repeatable extraction; None (the
            default) leaves it out of the call, for models that reject the parameter.
        reasoning_effort: How long a reasoning model thinks before it answers; None (the
            default) leaves it out of the call, so the model's default applies.
        max_output_tokens: The output limit of one attempt, reasoning tokens included.
        timeout_seconds: How long one attempt may take.
        max_attempts: Attempts per page, the first one included.
        retry_base_delay_seconds: The wait before the first retry; it doubles before each
            further retry.
        read_marks: Whether to also read dynamics, slurs and other marks.
        read_lyrics: Whether to also read the sung words.
        short_answers: Whether the notes are asked for in the short answer format.
        read_by_system: Whether the notes of a page with several systems are read one system
            at a time.
        ledger_line_rule: Whether the model is told to count the short lines of notes outside
            the staff.
        full_size_images: Whether the page image is read at its own size.
        short_marks_and_lyrics: Whether marks and sung words are asked for in the short answer
            format.
    """

    model: str
    temperature: float | None
    reasoning_effort: ReasoningEffort | None = None
    max_output_tokens: int
    timeout_seconds: float
    max_attempts: int
    retry_base_delay_seconds: float
    read_marks: bool = False
    read_lyrics: bool = False
    short_answers: bool = False
    read_by_system: bool = False
    ledger_line_rule: bool = False
    full_size_images: bool = False
    short_marks_and_lyrics: bool = False

    def __post_init__(self) -> None:
        """Require at least one attempt, so the stage always calls the model once."""
        require_at_least(
            field_name="max_attempts", value=self.max_attempts, minimum=MINIMUM_ATTEMPTS
        )


def transcription_settings_from_app_settings(*, settings: AppSettings) -> TranscriptionSettings:
    """Pick the transcription settings out of the application settings."""
    return TranscriptionSettings(
        model=settings.transcription_model,
        temperature=settings.transcription_temperature,
        reasoning_effort=reasoning_effort_from_setting(
            setting=settings.transcription_reasoning_effort
        ),
        max_output_tokens=settings.transcription_max_output_tokens,
        timeout_seconds=settings.transcription_timeout_seconds,
        max_attempts=settings.transcription_max_attempts,
        retry_base_delay_seconds=settings.transcription_retry_base_delay_seconds,
        read_marks=settings.transcription_read_marks,
        read_lyrics=settings.transcription_read_lyrics,
        short_answers=settings.transcription_short_answers,
        read_by_system=settings.transcription_read_by_system,
        ledger_line_rule=settings.transcription_ledger_line_rule,
        full_size_images=settings.transcription_full_size_images,
        short_marks_and_lyrics=settings.transcription_short_marks_and_lyrics,
    )

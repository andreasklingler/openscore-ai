import pytest

from app.core.config import AppSettings
from app.domain.validation import InvalidDomainValueError
from app.llm.transcription.settings import (
    TranscriptionSettings,
    transcription_settings_from_app_settings,
)


def test_transcription_settings_are_taken_from_app_settings() -> None:
    app_settings = AppSettings(
        transcription_model="gpt-test",
        transcription_temperature=0.5,
        transcription_max_output_tokens=1000,
        transcription_timeout_seconds=30,
        transcription_max_attempts=2,
        transcription_retry_base_delay_seconds=0.5,
    )

    settings = transcription_settings_from_app_settings(settings=app_settings)

    assert settings == TranscriptionSettings(
        model="gpt-test",
        temperature=0.5,
        max_output_tokens=1000,
        timeout_seconds=30,
        max_attempts=2,
        retry_base_delay_seconds=0.5,
    )


def test_transcription_settings_reject_zero_attempts() -> None:
    with pytest.raises(InvalidDomainValueError, match="max_attempts"):
        TranscriptionSettings(
            model="gpt-test",
            temperature=0,
            max_output_tokens=1000,
            timeout_seconds=30,
            max_attempts=0,
            retry_base_delay_seconds=0,
        )

from typing import get_args

import pytest

from app.core.config import (
    AppSettings,
    ReasoningEffortName,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.llm.calls.client import (
    ReasoningEffort,
)
from app.llm.calls.reasoning_effort import (
    reasoning_effort_from_setting,
)
from app.llm.transcription.notes.settings import (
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


def test_reasoning_effort_is_taken_from_app_settings() -> None:
    app_settings = AppSettings(transcription_reasoning_effort="low")

    settings = transcription_settings_from_app_settings(settings=app_settings)

    assert settings.reasoning_effort is ReasoningEffort.LOW


def test_reasoning_effort_left_unset_stays_unset() -> None:
    app_settings = AppSettings(transcription_reasoning_effort=None)

    settings = transcription_settings_from_app_settings(settings=app_settings)

    assert settings.reasoning_effort is None


def test_every_configurable_effort_name_is_a_client_effort() -> None:
    configurable_names = set(get_args(ReasoningEffortName.__value__))

    assert configurable_names == {effort.value for effort in ReasoningEffort}


@pytest.mark.parametrize("reasoning_effort", list(ReasoningEffort))
def test_every_effort_name_turns_into_its_client_effort(reasoning_effort: ReasoningEffort) -> None:
    assert reasoning_effort_from_setting(setting=reasoning_effort.value) is reasoning_effort


def test_reading_marks_is_taken_from_app_settings() -> None:
    app_settings = AppSettings(transcription_read_marks=True)

    settings = transcription_settings_from_app_settings(settings=app_settings)

    assert settings.read_marks

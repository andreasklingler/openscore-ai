import pytest

from app.core.config import (
    AppSettings,
)
from app.llm.calls.client import (
    ReasoningEffort,
)
from app.llm.calls.stage_call import (
    RetryLimits,
)
from app.llm.survey.settings import (
    SurveySettings,
    survey_settings_from_app_settings,
)


def test_survey_settings_are_taken_from_app_settings() -> None:
    app_settings = AppSettings(
        survey_model="gpt-test",
        survey_temperature=0.5,
        survey_reasoning_effort="medium",
        survey_max_output_tokens=1000,
        survey_timeout_seconds=30,
        survey_max_attempts=2,
        survey_retry_base_delay_seconds=0.5,
    )

    settings = survey_settings_from_app_settings(settings=app_settings)

    assert settings == SurveySettings(
        model="gpt-test",
        temperature=0.5,
        reasoning_effort=ReasoningEffort.MEDIUM,
        max_output_tokens=1000,
        timeout_seconds=30,
        retry_limits=RetryLimits(max_attempts=2, base_delay_seconds=0.5),
    )


def test_empty_temperature_and_effort_are_left_out_of_the_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENSCORE_SURVEY_TEMPERATURE", "")
    monkeypatch.setenv("OPENSCORE_SURVEY_REASONING_EFFORT", "")

    settings = survey_settings_from_app_settings(settings=AppSettings())

    assert settings.temperature is None
    assert settings.reasoning_effort is None

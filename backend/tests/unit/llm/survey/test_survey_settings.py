import pytest

from app.core.config import AppSettings
from app.llm.survey.settings import survey_settings_from_app_settings


def test_empty_temperature_and_effort_are_left_out_of_the_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENSCORE_SURVEY_TEMPERATURE", "")
    monkeypatch.setenv("OPENSCORE_SURVEY_REASONING_EFFORT", "")

    settings = survey_settings_from_app_settings(settings=AppSettings())

    assert settings.temperature is None
    assert settings.reasoning_effort is None

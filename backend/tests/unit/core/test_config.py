from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import AppSettings, LogFormat, LogLevel


@pytest.fixture(autouse=True)
def working_directory_without_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    # An empty working directory and no OpenScore variables, so a local `.env` cannot leak in.
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENSCORE_LOG_LEVEL", raising=False)
    monkeypatch.delenv("OPENSCORE_LOG_FORMAT", raising=False)
    monkeypatch.delenv("OPENSCORE_EVALUATION_DIRECTORY", raising=False)
    return tmp_path


def test_settings_read_prefixed_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENSCORE_LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("OPENSCORE_LOG_FORMAT", "json")

    settings = AppSettings()

    assert settings.log_level is LogLevel.DEBUG
    assert settings.log_format is LogFormat.JSON


def test_settings_reject_unknown_log_level(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENSCORE_LOG_LEVEL", "LOUD")

    with pytest.raises(ValidationError):
        AppSettings()


def test_settings_read_dotenv_file_in_working_directory(
    working_directory_without_settings: Path,
) -> None:
    dotenv_file = working_directory_without_settings / ".env"
    dotenv_file.write_text("OPENSCORE_LOG_FORMAT=json\n")

    settings = AppSettings()

    assert settings.log_format is LogFormat.JSON


def test_settings_read_an_empty_temperature_as_not_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENSCORE_TRANSCRIPTION_TEMPERATURE", "")

    settings = AppSettings()

    assert settings.transcription_temperature is None


@pytest.mark.parametrize("empty_key", ["", "   "])
def test_settings_read_an_empty_api_key_as_no_key(
    monkeypatch: pytest.MonkeyPatch, empty_key: str
) -> None:
    monkeypatch.setenv("OPENSCORE_OPENAI_API_KEY", empty_key)

    settings = AppSettings()

    assert settings.openai_api_key is None


def test_settings_read_the_api_key_line_left_empty_in_dotenv_as_no_key(
    monkeypatch: pytest.MonkeyPatch, working_directory_without_settings: Path
) -> None:
    monkeypatch.delenv("OPENSCORE_OPENAI_API_KEY", raising=False)
    (working_directory_without_settings / ".env").write_text("OPENSCORE_OPENAI_API_KEY=\n")

    settings = AppSettings()

    assert settings.openai_api_key is None


def test_settings_read_an_empty_reasoning_effort_as_not_sent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENSCORE_TRANSCRIPTION_REASONING_EFFORT", "")

    assert AppSettings().transcription_reasoning_effort is None


def test_settings_reject_an_unknown_reasoning_effort(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENSCORE_TRANSCRIPTION_REASONING_EFFORT", "fast")

    with pytest.raises(ValidationError):
        AppSettings()


def test_settings_read_an_empty_evaluation_directory_as_not_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENSCORE_EVALUATION_DIRECTORY", "")

    assert AppSettings().evaluation_directory is None

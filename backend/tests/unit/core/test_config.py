from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import (
    AppSettings,
    LogFormat,
    LogLevel,
)


@pytest.fixture(autouse=True)
def working_directory_without_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    # An empty working directory and no OpenScore variables, so a local `.env` cannot leak in.
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENSCORE_LOG_LEVEL", raising=False)
    monkeypatch.delenv("OPENSCORE_LOG_FORMAT", raising=False)
    monkeypatch.delenv("OPENSCORE_EVALUATION_DIRECTORY", raising=False)
    return tmp_path


def test_settings_default_to_info_level_text_logs() -> None:
    settings = AppSettings()

    assert settings.log_level is LogLevel.INFO
    assert settings.log_format is LogFormat.TEXT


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


def test_settings_are_immutable() -> None:
    settings = AppSettings()

    with pytest.raises(ValidationError):
        settings.log_level = LogLevel.DEBUG


def test_settings_default_data_directory_is_data_in_working_directory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENSCORE_DATA_DIRECTORY", raising=False)

    settings = AppSettings()

    assert settings.data_directory == Path("data")


def test_settings_read_data_directory_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENSCORE_DATA_DIRECTORY", "/var/lib/openscore")

    settings = AppSettings()

    assert settings.data_directory == Path("/var/lib/openscore")


def test_settings_default_to_a_sqlite_file_in_the_working_directory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENSCORE_DATABASE_URL", raising=False)

    settings = AppSettings()

    assert settings.database_url == "sqlite:///./openscore.db"


def test_settings_read_database_url_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENSCORE_DATABASE_URL", "sqlite:///data/jobs.db")

    settings = AppSettings()

    assert settings.database_url == "sqlite:///data/jobs.db"


def test_settings_default_to_the_recommended_reader_without_a_temperature(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENSCORE_TRANSCRIPTION_MODEL", raising=False)
    monkeypatch.delenv("OPENSCORE_TRANSCRIPTION_TEMPERATURE", raising=False)

    settings = AppSettings()

    assert settings.transcription_model == "gpt-6.2-sol"
    # gpt-6.2-sol rejects the temperature parameter, so by default none is sent.
    assert settings.transcription_temperature is None


def test_settings_read_transcription_limits_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENSCORE_TRANSCRIPTION_MAX_OUTPUT_TOKENS", "16000")
    monkeypatch.setenv("OPENSCORE_TRANSCRIPTION_TIMEOUT_SECONDS", "120")
    monkeypatch.setenv("OPENSCORE_TRANSCRIPTION_MAX_ATTEMPTS", "5")
    monkeypatch.setenv("OPENSCORE_TRANSCRIPTION_RETRY_BASE_DELAY_SECONDS", "1.5")
    monkeypatch.setenv("OPENSCORE_SHEET_TOKEN_LIMIT", "250000")

    settings = AppSettings()

    assert settings.transcription_max_output_tokens == 16000
    assert settings.transcription_timeout_seconds == 120
    assert settings.transcription_max_attempts == 5
    assert settings.transcription_retry_base_delay_seconds == 1.5
    assert settings.sheet_token_limit == 250000


def test_settings_reject_zero_transcription_attempts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENSCORE_TRANSCRIPTION_MAX_ATTEMPTS", "0")

    with pytest.raises(ValidationError):
        AppSettings()


def test_settings_read_three_pages_in_parallel_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENSCORE_TRANSCRIPTION_PARALLEL_PAGES", raising=False)

    assert AppSettings().transcription_parallel_pages == 3


def test_settings_read_the_parallel_pages_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENSCORE_TRANSCRIPTION_PARALLEL_PAGES", "1")

    assert AppSettings().transcription_parallel_pages == 1


def test_settings_reject_zero_parallel_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENSCORE_TRANSCRIPTION_PARALLEL_PAGES", "0")

    with pytest.raises(ValidationError):
        AppSettings()


def test_settings_reject_a_temperature_above_two(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENSCORE_TRANSCRIPTION_TEMPERATURE", "2.5")

    with pytest.raises(ValidationError):
        AppSettings()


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


def test_settings_default_to_the_first_guess_rule_check_thresholds() -> None:
    settings = AppSettings()

    assert settings.review_low_confidence_threshold == 0.6
    assert settings.review_max_ledger_lines == 5


def test_settings_reject_a_low_confidence_threshold_above_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENSCORE_REVIEW_LOW_CONFIDENCE_THRESHOLD", "1.5")

    with pytest.raises(ValidationError):
        AppSettings()


def test_settings_leave_out_the_reasoning_effort_by_default() -> None:
    assert AppSettings().transcription_reasoning_effort is None


def test_settings_read_the_reasoning_effort(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENSCORE_TRANSCRIPTION_REASONING_EFFORT", "low")

    assert AppSettings().transcription_reasoning_effort == "low"


def test_settings_read_an_empty_reasoning_effort_as_not_sent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENSCORE_TRANSCRIPTION_REASONING_EFFORT", "")

    assert AppSettings().transcription_reasoning_effort is None


def test_settings_reject_an_unknown_reasoning_effort(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENSCORE_TRANSCRIPTION_REASONING_EFFORT", "fast")

    with pytest.raises(ValidationError):
        AppSettings()


def test_settings_have_no_evaluation_directory_by_default() -> None:
    assert AppSettings().evaluation_directory is None


def test_settings_read_the_evaluation_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("OPENSCORE_EVALUATION_DIRECTORY", str(tmp_path))

    assert AppSettings().evaluation_directory == tmp_path


def test_settings_read_an_empty_evaluation_directory_as_not_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENSCORE_EVALUATION_DIRECTORY", "")

    assert AppSettings().evaluation_directory is None


def test_settings_survey_with_the_cheap_model_and_medium_effort_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENSCORE_SURVEY_MODEL", raising=False)
    monkeypatch.delenv("OPENSCORE_SURVEY_TEMPERATURE", raising=False)
    monkeypatch.delenv("OPENSCORE_SURVEY_REASONING_EFFORT", raising=False)

    settings = AppSettings()

    assert settings.survey_model == "gpt-6-luna"
    assert settings.survey_temperature is None
    assert settings.survey_reasoning_effort == "medium"

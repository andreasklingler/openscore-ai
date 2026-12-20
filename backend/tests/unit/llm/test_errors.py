from http import HTTPStatus

from app.domain.errors import ErrorCode, OpenScoreError
from app.llm.client import LlmTokenUsage
from app.llm.errors import LlmNotConfiguredError, LlmOutputTruncatedError, TransientLlmError


def test_llm_call_error_carries_usage_of_failed_attempt() -> None:
    usage = LlmTokenUsage(input_tokens=1200, output_tokens=0)

    error = TransientLlmError(message="Timed out.", usage=usage)

    assert error.usage == usage
    assert error.message == "Timed out."


def test_llm_call_errors_are_openscore_errors_reported_as_bad_gateway() -> None:
    usage = LlmTokenUsage(input_tokens=1200, output_tokens=4000)

    error = LlmOutputTruncatedError(message="Cut off.", usage=usage)

    assert isinstance(error, OpenScoreError)
    assert error.error_code is ErrorCode.LLM_CALL_FAILED
    assert error.http_status is HTTPStatus.BAD_GATEWAY


def test_missing_configuration_is_reported_as_service_unavailable() -> None:
    error = LlmNotConfiguredError(message="No key.")

    assert error.error_code is ErrorCode.LLM_NOT_CONFIGURED
    assert error.http_status is HTTPStatus.SERVICE_UNAVAILABLE

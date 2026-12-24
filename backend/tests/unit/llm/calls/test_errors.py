from http import HTTPStatus

from app.domain.shared.errors import (
    ErrorCode,
    OpenScoreError,
)
from app.llm.calls.client import (
    LlmTokenUsage,
)
from app.llm.calls.errors import (
    InvalidLlmOutputError,
    LlmNotConfiguredError,
    LlmOutputTruncatedError,
    SheetBudgetExceededError,
    TransientLlmError,
)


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


def test_invalid_output_is_reported_as_bad_gateway() -> None:
    error = InvalidLlmOutputError(message="Invalid.")

    assert error.error_code is ErrorCode.LLM_OUTPUT_INVALID
    assert error.http_status is HTTPStatus.BAD_GATEWAY


def test_used_up_sheet_budget_is_reported_as_service_unavailable() -> None:
    error = SheetBudgetExceededError(message="Used up.")

    assert error.error_code is ErrorCode.SHEET_BUDGET_EXCEEDED
    assert error.http_status is HTTPStatus.SERVICE_UNAVAILABLE

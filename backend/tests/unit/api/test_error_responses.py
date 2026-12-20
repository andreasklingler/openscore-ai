from http import HTTPStatus

from app.api.error_responses import error_code_for_framework_http_status
from app.core.errors import ErrorCode


def test_other_client_errors_from_framework_count_as_invalid_request() -> None:
    error_code = error_code_for_framework_http_status(http_status=HTTPStatus.BAD_REQUEST)

    assert error_code is ErrorCode.INVALID_REQUEST


def test_server_errors_from_framework_count_as_internal_error() -> None:
    error_code = error_code_for_framework_http_status(http_status=HTTPStatus.SERVICE_UNAVAILABLE)

    assert error_code is ErrorCode.INTERNAL_ERROR

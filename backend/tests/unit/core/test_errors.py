from http import HTTPStatus

from app.core.errors import ErrorCode, OpenScoreError


def test_base_error_reports_internal_error() -> None:
    error = OpenScoreError(message="Something went wrong.")

    assert error.error_code is ErrorCode.INTERNAL_ERROR
    assert error.http_status is HTTPStatus.INTERNAL_SERVER_ERROR


def test_error_keeps_message_for_user_and_traceback() -> None:
    error = OpenScoreError(message="Something went wrong.")

    assert error.message == "Something went wrong."
    assert str(error) == "Something went wrong."

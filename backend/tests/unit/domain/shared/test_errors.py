from http import HTTPStatus

from app.domain.shared.errors import (
    ErrorCode,
    OpenScoreError,
)


class _NoOverridesError(OpenScoreError):
    pass


def test_error_without_overrides_is_reported_as_internal_error() -> None:
    error = _NoOverridesError(message="Something went wrong.")

    assert error.error_code is ErrorCode.INTERNAL_ERROR
    assert error.http_status is HTTPStatus.INTERNAL_SERVER_ERROR


def test_error_keeps_message_for_user_and_traceback() -> None:
    error = _NoOverridesError(message="Something went wrong.")

    assert error.message == "Something went wrong."
    assert str(error) == "Something went wrong."

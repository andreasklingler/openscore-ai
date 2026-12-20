from http import HTTPStatus

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import AppSettings, LogFormat, LogLevel
from app.core.errors import ErrorCode, OpenScoreError
from app.main import create_app

_TEST_SETTINGS = AppSettings(log_level=LogLevel.INFO, log_format=LogFormat.TEXT)


class _ExampleNotFoundError(OpenScoreError):
    error_code = ErrorCode.INTERNAL_ERROR
    http_status = HTTPStatus.NOT_FOUND


def _raise_example_not_found() -> None:
    raise _ExampleNotFoundError(message="The example was not found.")


def _raise_base_error() -> None:
    raise OpenScoreError(message="Something went wrong.")


def _app_with_failing_routes() -> FastAPI:
    application = create_app(settings=_TEST_SETTINGS)
    application.add_api_route(path="/example-not-found", endpoint=_raise_example_not_found)
    application.add_api_route(path="/base-error", endpoint=_raise_base_error)
    return application


def test_subclass_error_uses_its_status_and_json_shape() -> None:
    client = TestClient(_app_with_failing_routes())

    response = client.get("/example-not-found")

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json() == {
        "error": {"code": "internal_error", "message": "The example was not found."}
    }


def test_base_error_answers_internal_server_error() -> None:
    client = TestClient(_app_with_failing_routes())

    response = client.get("/base-error")

    assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
    assert response.json() == {
        "error": {"code": "internal_error", "message": "Something went wrong."}
    }

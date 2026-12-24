from http import HTTPStatus

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.config import load_settings
from app.domain.shared.errors import ErrorCode, OpenScoreError
from app.main import create_app


class _OwnStatusError(OpenScoreError):
    # ErrorCode has no client error code yet, so only the status differs from the default.
    error_code = ErrorCode.INVALID_REQUEST
    http_status = HTTPStatus.NOT_FOUND


def _raise_error_with_own_status() -> None:
    raise _OwnStatusError(message="The example was not found.")


def _raise_unexpected_error() -> None:
    raise RuntimeError("secret sheet text")


def _count_pages(page_count: int) -> dict[str, int]:
    return {"page_count": page_count}


class _PageCountBody(BaseModel):
    page_count: int


def _count_pages_from_body(body: _PageCountBody) -> dict[str, int]:
    return {"page_count": body.page_count}


class _ServerSideError(OpenScoreError):
    pass


def _raise_server_side_error() -> None:
    raise _ServerSideError(message="Something went wrong.")


def _app_with_test_routes() -> FastAPI:
    application = create_app(settings=load_settings())
    application.add_api_route(path="/own-status", endpoint=_raise_error_with_own_status)
    application.add_api_route(path="/unexpected", endpoint=_raise_unexpected_error)
    application.add_api_route(path="/pages", endpoint=_count_pages)
    application.add_api_route(path="/body", endpoint=_count_pages_from_body, methods=["POST"])
    application.add_api_route(path="/server-side", endpoint=_raise_server_side_error)
    return application


def test_openscore_error_uses_its_code_status_and_message() -> None:
    client = TestClient(_app_with_test_routes())

    response = client.get("/own-status")

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json() == {
        "error": {"code": "invalid_request", "message": "The example was not found."}
    }


def test_validation_error_answers_invalid_request_with_locations() -> None:
    client = TestClient(_app_with_test_routes())

    response = client.get("/pages", params={"page_count": "many"})

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert error["message"] == "The request is not valid."
    assert error["details"][0]["location"] == "query.page_count"


def test_body_validation_error_names_body_location() -> None:
    client = TestClient(_app_with_test_routes())

    response = client.post("/body", json={"page_count": "many"})

    assert response.json()["error"]["details"][0]["location"] == "body.page_count"


def test_server_side_openscore_error_is_logged_as_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = TestClient(_app_with_test_routes())

    client.get("/server-side")

    error_messages = [
        record.getMessage() for record in caplog.records if record.levelname == "ERROR"
    ]
    assert error_messages == ["Request to /server-side failed with internal_error"]


def test_validation_error_does_not_echo_input_values() -> None:
    client = TestClient(_app_with_test_routes())

    response = client.get("/pages", params={"page_count": "secret sheet text"})

    assert "secret sheet text" not in response.text


def test_unknown_route_answers_not_found() -> None:
    client = TestClient(_app_with_test_routes())

    response = client.get("/no-such-route")

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json() == {"error": {"code": "not_found", "message": "Not Found"}}


def test_wrong_method_answers_method_not_allowed() -> None:
    client = TestClient(_app_with_test_routes())

    response = client.post("/pages")

    assert response.status_code == HTTPStatus.METHOD_NOT_ALLOWED
    assert response.json()["error"]["code"] == "method_not_allowed"
    assert response.headers["allow"] == "GET"


def test_unexpected_error_answers_generic_internal_error() -> None:
    client = TestClient(_app_with_test_routes())

    response = client.get("/unexpected")

    assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
    assert response.json() == {
        "error": {"code": "internal_error", "message": "An unexpected error occurred."}
    }


def test_unexpected_error_logs_type_and_path_only(caplog: pytest.LogCaptureFixture) -> None:
    client = TestClient(_app_with_test_routes())

    client.get("/unexpected")

    logged_messages = [record.getMessage() for record in caplog.records]
    assert "Request to /unexpected failed with unexpected RuntimeError" in logged_messages
    assert all("secret sheet text" not in message for message in logged_messages)
    assert all(record.exc_info is None for record in caplog.records)

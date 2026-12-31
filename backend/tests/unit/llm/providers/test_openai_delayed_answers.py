"""Delayed answers: the client sends once, then asks until the answer is there."""

import json
from collections.abc import Iterator
from dataclasses import replace

import httpx2
import pytest

from app.llm.calls.client import CompletionWindow, LlmResponse
from app.llm.calls.errors import TransientLlmError
from app.llm.providers import openai_answers
from tests.unit.llm.providers.test_openai_provider import (
    OUTPUT_TEXT,
    api_response_json,
    example_request,
    message_output,
    openai_client_for_handler,
)

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(openai_answers, "DELAYED_ANSWER_POLL_SECONDS", 0)


def still_working() -> httpx2.Response:
    body = api_response_json(status="queued", output=[], incomplete_reason=None)
    return httpx2.Response(200, json=body)


def finished() -> httpx2.Response:
    output = message_output(content_part={"type": "output_text", "text": OUTPUT_TEXT})
    body = api_response_json(status="completed", output=output, incomplete_reason=None)
    return httpx2.Response(200, json=body)


class ScriptedServer:
    """Answers one request after the other from a script; `None` is a lost connection."""

    def __init__(self, *answers: httpx2.Response | None) -> None:
        self._answers: Iterator[httpx2.Response | None] = iter(answers)
        self.received_requests: list[httpx2.Request] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.received_requests.append(request)
        answer = next(self._answers)
        if answer is None:
            raise httpx2.ConnectError("no network", request=request)
        return answer


async def complete_delayed(*, server: ScriptedServer) -> LlmResponse:
    client = openai_client_for_handler(handler=server.handle)
    request = replace(example_request(), completion_window=CompletionWindow.EIGHT_HOURS)
    return await client.complete(request=request)


async def test_delayed_answer_is_sent_once_and_asked_for_until_it_is_there() -> None:
    server = ScriptedServer(still_working(), still_working(), finished())

    response = await complete_delayed(server=server)

    assert response.output_text == OUTPUT_TEXT
    assert [request.method for request in server.received_requests] == ["POST", "GET", "GET"]
    sent = json.loads(server.received_requests[0].read())
    assert sent["background"] is True
    assert sent["background_options"] == {"completion_window": "8h"}
    assert sent["service_tier"] == "default"


async def test_lost_connection_and_server_error_while_waiting_send_nothing_anew() -> None:
    server = ScriptedServer(still_working(), None, httpx2.Response(500, json={}), finished())

    response = await complete_delayed(server=server)

    assert response.output_text == OUTPUT_TEXT
    assert [request.method for request in server.received_requests] == ["POST", "GET", "GET", "GET"]


async def test_unreadable_status_answer_is_asked_for_again() -> None:
    broken = httpx2.Response(200, content=b"{", headers={"content-type": "application/json"})
    server = ScriptedServer(still_working(), broken, finished())

    response = await complete_delayed(server=server)

    assert response.output_text == OUTPUT_TEXT


async def test_overdue_request_is_cancelled_before_it_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(openai_answers, "DELAYED_ANSWER_DEADLINE_SECONDS", -1)
    server = ScriptedServer(still_working(), still_working(), still_working())

    with pytest.raises(TransientLlmError):
        await complete_delayed(server=server)

    assert server.received_requests[-1].url.path.endswith("/resp_1/cancel")


async def test_answer_no_longer_kept_is_a_transient_error() -> None:
    server = ScriptedServer(still_working(), httpx2.Response(404, json={}))

    with pytest.raises(TransientLlmError):
        await complete_delayed(server=server)

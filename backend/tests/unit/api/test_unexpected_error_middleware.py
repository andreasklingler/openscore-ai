import pytest
from starlette.types import Message, Receive, Scope, Send

from app.api.shared.unexpected_error_middleware import UnexpectedErrorMiddleware
from app.core.config import load_settings
from app.main import create_app

_HTTP_SCOPE: Scope = {
    "type": "http",
    "method": "GET",
    "path": "/streaming",
    "headers": [],
    "query_string": b"",
}


async def _receive_nothing() -> Message:
    return {"type": "http.disconnect"}


async def _start_response_then_fail(scope: Scope, receive: Receive, send: Send) -> None:
    await send({"type": "http.response.start", "status": 200, "headers": []})
    raise RuntimeError("secret sheet text")


def test_unexpected_error_middleware_is_outermost_user_middleware() -> None:
    application = create_app(settings=load_settings())

    outermost_middleware = application.user_middleware[0]

    assert outermost_middleware.cls is UnexpectedErrorMiddleware


@pytest.mark.anyio
async def test_error_after_response_start_sends_no_second_response() -> None:
    sent_messages: list[Message] = []

    async def record_message(message: Message) -> None:
        sent_messages.append(message)

    middleware = UnexpectedErrorMiddleware(_start_response_then_fail)

    await middleware(_HTTP_SCOPE, _receive_nothing, record_message)

    assert [message["type"] for message in sent_messages] == ["http.response.start"]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"

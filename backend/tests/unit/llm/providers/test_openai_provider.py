import base64
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field, replace

import httpx2
import pytest
from openai import AsyncOpenAI
from pydantic import JsonValue, SecretStr

from app.core.config import (
    AppSettings,
)
from app.llm.calls.client import (
    ImageMediaType,
    LlmImage,
    LlmProvider,
    LlmRequest,
    LlmResponse,
    LlmTokenUsage,
    PromptVersion,
    ReasoningEffort,
)
from app.llm.calls.errors import (
    LlmNotConfiguredError,
    LlmOutputTruncatedError,
    LlmRefusalError,
    LlmRequestRejectedError,
    TransientLlmError,
)
from app.llm.providers.openai_provider import (
    OpenAiLlmClient,
    create_openai_llm_client,
)

pytestmark = pytest.mark.anyio

FAKE_API_KEY = "test-key-not-real"
FAKE_IMAGE_BYTES = b"fake png bytes"
OUTPUT_TEXT = '{"measures": []}'
INSTRUCTIONS = "Read the page."
USAGE_JSON: JsonValue = {
    "input_tokens": 1200,
    "output_tokens": 300,
    "total_tokens": 1500,
    "input_tokens_details": {"cached_tokens": 0},
    "output_tokens_details": {"reasoning_tokens": 0},
}
EXPECTED_USAGE = LlmTokenUsage(input_tokens=1200, output_tokens=300)

RequestHandler = Callable[[httpx2.Request], httpx2.Response]


@dataclass(kw_only=True)
class FakeOpenAiServer:
    """Answers every request with one prepared response and remembers what was sent."""

    response: httpx2.Response
    received_requests: list[httpx2.Request] = field(default_factory=list[httpx2.Request])

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.received_requests.append(request)
        return self.response


def openai_client_for_handler(*, handler: RequestHandler) -> OpenAiLlmClient:
    http_client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    sdk_client = AsyncOpenAI(api_key=FAKE_API_KEY, http_client=http_client, max_retries=0)
    return OpenAiLlmClient(sdk_client=sdk_client)


async def complete_with_fake_server(*, server: FakeOpenAiServer) -> LlmResponse:
    client = openai_client_for_handler(handler=server.handle)
    return await client.complete(request=example_request())


def example_request() -> LlmRequest:
    return LlmRequest(
        model="gpt-test",
        temperature=0,
        prompt_version=PromptVersion("transcription/v1"),
        instructions=INSTRUCTIONS,
        page_image=LlmImage(media_type=ImageMediaType.PNG, data=FAKE_IMAGE_BYTES),
        output_schema_name="page_transcription",
        output_json_schema={"type": "object", "properties": {}, "additionalProperties": False},
        max_output_tokens=4000,
        timeout_seconds=90,
    )


def api_response_json(
    *, status: str, output: JsonValue, incomplete_reason: str | None
) -> dict[str, JsonValue]:
    incomplete_details: JsonValue = (
        None if incomplete_reason is None else {"reason": incomplete_reason}
    )
    return {
        "id": "resp_1",
        "object": "response",
        "created_at": 0,
        "model": "gpt-test",
        "status": status,
        "incomplete_details": incomplete_details,
        "output": output,
        "usage": USAGE_JSON,
        "parallel_tool_calls": True,
        "tool_choice": "auto",
        "tools": [],
    }


def message_output(*, content_part: JsonValue) -> JsonValue:
    return [
        {
            "type": "message",
            "id": "msg_1",
            "role": "assistant",
            "status": "completed",
            "content": [content_part],
        }
    ]


TEXT_OUTPUT = message_output(
    content_part={"type": "output_text", "text": OUTPUT_TEXT, "annotations": []}
)
REFUSAL_OUTPUT = message_output(content_part={"type": "refusal", "refusal": "I can't help."})


def fake_server_answering(
    *, status: str, output: JsonValue, incomplete_reason: str | None
) -> FakeOpenAiServer:
    body = api_response_json(status=status, output=output, incomplete_reason=incomplete_reason)
    return FakeOpenAiServer(response=httpx2.Response(200, json=body))


def fake_server_with_http_error(*, status_code: int) -> FakeOpenAiServer:
    return fake_server_with_error_code(status_code=status_code, error_code=None)


def fake_server_with_error_code(*, status_code: int, error_code: str | None) -> FakeOpenAiServer:
    body = {"error": {"message": "error", "type": "error", "code": error_code, "param": None}}
    return FakeOpenAiServer(response=httpx2.Response(status_code, json=body))


def sent_json(*, server: FakeOpenAiServer) -> dict[str, JsonValue]:
    sent_body: dict[str, JsonValue] = json.loads(server.received_requests[0].content)
    return sent_body


async def test_complete_returns_output_text_and_usage() -> None:
    server = fake_server_answering(status="completed", output=TEXT_OUTPUT, incomplete_reason=None)

    response = await complete_with_fake_server(server=server)

    assert response == LlmResponse(output_text=OUTPUT_TEXT, usage=EXPECTED_USAGE)


async def test_complete_sends_model_limits_and_instructions_without_storing() -> None:
    server = fake_server_answering(status="completed", output=TEXT_OUTPUT, incomplete_reason=None)

    await complete_with_fake_server(server=server)

    body = sent_json(server=server)
    assert body["model"] == "gpt-test"
    assert body["temperature"] == 0
    assert body["max_output_tokens"] == 4000
    assert body["instructions"] == INSTRUCTIONS
    assert body["store"] is False


async def test_complete_leaves_out_a_temperature_of_none() -> None:
    server = fake_server_answering(status="completed", output=TEXT_OUTPUT, incomplete_reason=None)
    client = openai_client_for_handler(handler=server.handle)
    request_without_temperature = replace(example_request(), temperature=None)

    await client.complete(request=request_without_temperature)

    assert "temperature" not in sent_json(server=server)


async def test_complete_leaves_out_a_reasoning_effort_of_none() -> None:
    server = fake_server_answering(status="completed", output=TEXT_OUTPUT, incomplete_reason=None)

    await complete_with_fake_server(server=server)

    assert "reasoning" not in sent_json(server=server)


@pytest.mark.parametrize("reasoning_effort", list(ReasoningEffort))
async def test_complete_sends_the_reasoning_effort(reasoning_effort: ReasoningEffort) -> None:
    server = fake_server_answering(status="completed", output=TEXT_OUTPUT, incomplete_reason=None)
    client = openai_client_for_handler(handler=server.handle)
    request_with_effort = replace(example_request(), reasoning_effort=reasoning_effort)

    await client.complete(request=request_with_effort)

    assert sent_json(server=server)["reasoning"] == {"effort": reasoning_effort.value}


async def test_complete_sends_image_as_base64_data_url() -> None:
    server = fake_server_answering(status="completed", output=TEXT_OUTPUT, incomplete_reason=None)
    encoded_image = base64.b64encode(FAKE_IMAGE_BYTES).decode("ascii")

    await complete_with_fake_server(server=server)

    assert sent_json(server=server)["input"] == [
        {
            "role": "user",
            "content": [
                {
                    "type": "input_image",
                    "image_url": f"data:image/png;base64,{encoded_image}",
                    "detail": "high",
                }
            ],
        }
    ]


async def test_complete_asks_for_strict_json_schema_output() -> None:
    server = fake_server_answering(status="completed", output=TEXT_OUTPUT, incomplete_reason=None)

    await complete_with_fake_server(server=server)

    assert sent_json(server=server)["text"] == {
        "format": {
            "type": "json_schema",
            "name": "page_transcription",
            "schema": {"type": "object", "properties": {}, "additionalProperties": False},
            "strict": True,
        }
    }


async def test_server_error_is_transient_and_not_retried_inside_the_client() -> None:
    server = fake_server_with_http_error(status_code=500)

    with pytest.raises(TransientLlmError):
        await complete_with_fake_server(server=server)

    assert len(server.received_requests) == 1


@pytest.mark.parametrize("status_code", [408, 409, 502, 503])
async def test_retryable_statuses_are_transient(status_code: int) -> None:
    server = fake_server_with_http_error(status_code=status_code)

    with pytest.raises(TransientLlmError):
        await complete_with_fake_server(server=server)


async def test_exhausted_quota_rejects_the_request() -> None:
    server = fake_server_with_error_code(status_code=429, error_code="insufficient_quota")

    with pytest.raises(LlmRequestRejectedError):
        await complete_with_fake_server(server=server)


async def test_used_up_credits_reject_the_request() -> None:
    # What OpenAI answered a prepaid account with no credits left (2026-12).
    body = {
        "error": {
            "message": "You have no credits remaining.",
            "type": "insufficient_quota",
            "code": "credit_balance_exhausted",
            "param": None,
        }
    }
    server = FakeOpenAiServer(response=httpx2.Response(429, json=body))

    with pytest.raises(LlmRequestRejectedError):
        await complete_with_fake_server(server=server)


async def test_connection_error_is_transient_without_tokens() -> None:
    def refuse_connection(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("connection refused", request=request)

    client = openai_client_for_handler(handler=refuse_connection)

    with pytest.raises(TransientLlmError) as raised:
        await client.complete(request=example_request())

    assert raised.value.usage == LlmTokenUsage(input_tokens=0, output_tokens=0)


async def test_rate_limit_is_transient_without_tokens() -> None:
    server = fake_server_with_http_error(status_code=429)

    with pytest.raises(TransientLlmError) as raised:
        await complete_with_fake_server(server=server)

    assert raised.value.usage == LlmTokenUsage(input_tokens=0, output_tokens=0)


@pytest.mark.parametrize("status_code", [400, 401, 403, 404])
async def test_client_errors_reject_the_request(status_code: int) -> None:
    server = fake_server_with_http_error(status_code=status_code)

    with pytest.raises(LlmRequestRejectedError):
        await complete_with_fake_server(server=server)


async def test_timeout_is_transient_without_tokens() -> None:
    def raise_timeout(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("timed out", request=request)

    client = openai_client_for_handler(handler=raise_timeout)

    with pytest.raises(TransientLlmError) as raised:
        await client.complete(request=example_request())

    assert raised.value.usage == LlmTokenUsage(input_tokens=0, output_tokens=0)


async def test_output_cut_off_at_token_limit_is_truncated_with_usage() -> None:
    server = fake_server_answering(
        status="incomplete", output=TEXT_OUTPUT, incomplete_reason="max_output_tokens"
    )

    with pytest.raises(LlmOutputTruncatedError) as raised:
        await complete_with_fake_server(server=server)

    assert raised.value.usage == EXPECTED_USAGE


async def test_content_filter_stop_is_a_refusal_with_usage() -> None:
    server = fake_server_answering(
        status="incomplete", output=TEXT_OUTPUT, incomplete_reason="content_filter"
    )

    with pytest.raises(LlmRefusalError) as raised:
        await complete_with_fake_server(server=server)

    assert raised.value.usage == EXPECTED_USAGE


async def test_model_refusal_is_a_refusal_with_usage() -> None:
    server = fake_server_answering(
        status="completed", output=REFUSAL_OUTPUT, incomplete_reason=None
    )

    with pytest.raises(LlmRefusalError) as raised:
        await complete_with_fake_server(server=server)

    assert raised.value.usage == EXPECTED_USAGE


async def test_refusal_after_a_reasoning_item_is_found() -> None:
    reasoning_item: JsonValue = {"type": "reasoning", "id": "rs_1", "summary": []}
    refusal_message: JsonValue = {
        "type": "message",
        "id": "msg_1",
        "role": "assistant",
        "status": "completed",
        "content": [{"type": "refusal", "refusal": "I can't help."}],
    }
    server = fake_server_answering(
        status="completed", output=[reasoning_item, refusal_message], incomplete_reason=None
    )

    with pytest.raises(LlmRefusalError):
        await complete_with_fake_server(server=server)


async def test_response_without_usage_counts_no_tokens() -> None:
    body = api_response_json(status="completed", output=TEXT_OUTPUT, incomplete_reason=None)
    body_without_usage: dict[str, JsonValue] = {**body, "usage": None}
    server = FakeOpenAiServer(response=httpx2.Response(200, json=body_without_usage))

    response = await complete_with_fake_server(server=server)

    assert response.usage == LlmTokenUsage(input_tokens=0, output_tokens=0)


async def test_failed_response_is_transient_with_usage() -> None:
    server = fake_server_answering(status="failed", output=[], incomplete_reason=None)

    with pytest.raises(TransientLlmError) as raised:
        await complete_with_fake_server(server=server)

    assert raised.value.usage == EXPECTED_USAGE


async def test_complete_logs_provider_model_and_tokens(caplog: pytest.LogCaptureFixture) -> None:
    server = fake_server_answering(status="completed", output=TEXT_OUTPUT, incomplete_reason=None)
    caplog.set_level(logging.INFO)

    await complete_with_fake_server(server=server)

    assert (
        "provider=openai model=gpt-test prompt_version=transcription/v1 "
        "input_tokens=1200 output_tokens=300 outcome=success"
    ) in caplog.text


async def test_complete_never_logs_prompt_or_output(caplog: pytest.LogCaptureFixture) -> None:
    server = fake_server_answering(status="completed", output=TEXT_OUTPUT, incomplete_reason=None)
    caplog.set_level(logging.DEBUG)

    await complete_with_fake_server(server=server)

    assert INSTRUCTIONS not in caplog.text
    assert OUTPUT_TEXT not in caplog.text
    assert base64.b64encode(FAKE_IMAGE_BYTES).decode("ascii") not in caplog.text


async def test_failed_call_is_logged_with_error_type(caplog: pytest.LogCaptureFixture) -> None:
    server = fake_server_with_http_error(status_code=401)
    caplog.set_level(logging.INFO)

    with pytest.raises(LlmRequestRejectedError):
        await complete_with_fake_server(server=server)

    assert "outcome=LlmRequestRejectedError" in caplog.text


def test_create_client_without_api_key_fails() -> None:
    settings = AppSettings(openai_api_key=None)

    with pytest.raises(LlmNotConfiguredError):
        create_openai_llm_client(settings=settings)


def test_created_client_calls_openai_and_hides_key_in_repr() -> None:
    settings = AppSettings(openai_api_key=SecretStr(FAKE_API_KEY))

    client = create_openai_llm_client(settings=settings)

    assert client.provider is LlmProvider.OPENAI
    assert FAKE_API_KEY not in repr(client)


async def test_unreadable_answer_is_transient() -> None:
    unreadable_response = httpx2.Response(
        200, content=b"not json", headers={"content-type": "application/json"}
    )
    server = FakeOpenAiServer(response=unreadable_response)

    with pytest.raises(TransientLlmError):
        await complete_with_fake_server(server=server)

import logging
from pathlib import Path

import pytest
from pydantic import SecretStr

from app.core.config import (
    AppSettings,
)
from app.llm.calls.client import (
    NO_TOKENS_USED,
    ImageMediaType,
    LlmImage,
    LlmProvider,
    LlmRequest,
    PromptVersion,
)
from app.llm.calls.errors import (
    LlmRequestRejectedError,
)
from app.llm.providers.openai_provider import (
    OpenAiLlmClient,
)
from app.llm.providers.unconfigured_client import (
    UnconfiguredLlmClient,
    create_llm_client_or_stand_in,
)


def any_request() -> LlmRequest:
    return LlmRequest(
        model="gpt-test",
        temperature=0,
        prompt_version=PromptVersion("transcription/v1"),
        instructions="Read the page.",
        page_image=LlmImage(media_type=ImageMediaType.PNG, data=b"png"),
        output_schema_name="page",
        output_json_schema={"type": "object"},
        max_output_tokens=100,
        timeout_seconds=10,
    )


@pytest.mark.anyio
async def test_the_stand_in_rejects_every_request_without_using_tokens() -> None:
    client = UnconfiguredLlmClient()

    with pytest.raises(LlmRequestRejectedError) as raised:
        await client.complete(request=any_request())

    assert raised.value.usage == NO_TOKENS_USED
    assert client.provider is LlmProvider.OPENAI


def test_without_an_api_key_the_stand_in_is_used_and_a_warning_says_why(
    caplog: pytest.LogCaptureFixture,
) -> None:
    settings = AppSettings(openai_api_key=None)

    client = create_llm_client_or_stand_in(settings=settings)

    assert isinstance(client, UnconfiguredLlmClient)
    assert caplog.record_tuples[-1][1] == logging.WARNING
    assert "OPENSCORE_OPENAI_API_KEY" in caplog.text


def test_with_the_api_key_line_left_empty_the_stand_in_is_used(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # `.env.example` ships the key line empty; a copied `.env` must not crash the worker.
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("OPENSCORE_OPENAI_API_KEY=\n")
    monkeypatch.delenv("OPENSCORE_OPENAI_API_KEY", raising=False)
    settings = AppSettings()

    client = create_llm_client_or_stand_in(settings=settings)

    assert isinstance(client, UnconfiguredLlmClient)


def test_with_an_api_key_the_openai_client_is_used() -> None:
    settings = AppSettings(openai_api_key=SecretStr("sk-test"))

    client = create_llm_client_or_stand_in(settings=settings)

    assert isinstance(client, OpenAiLlmClient)

from dataclasses import dataclass

import pytest

from app.llm.calls.client import (
    ImageMediaType,
    LlmImage,
    LlmRequest,
    LlmTokenUsage,
    PromptVersion,
)

PAGE_IMAGE_BYTES = b"page image bytes"
INSTRUCTIONS = "Read the page."


@dataclass(frozen=True, slots=True, kw_only=True)
class RequestLimits:
    output_schema_name: str = "page_transcription"
    max_output_tokens: int = 4000
    timeout_seconds: float = 90


def request_with(*, limits: RequestLimits) -> LlmRequest:
    return LlmRequest(
        model="gpt-test",
        temperature=0,
        prompt_version=PromptVersion("transcription/v1"),
        instructions=INSTRUCTIONS,
        page_image=LlmImage(media_type=ImageMediaType.PNG, data=PAGE_IMAGE_BYTES),
        output_schema_name=limits.output_schema_name,
        output_json_schema={"type": "object"},
        max_output_tokens=limits.max_output_tokens,
        timeout_seconds=limits.timeout_seconds,
    )


def test_token_usage_keeps_input_and_output_tokens() -> None:
    usage = LlmTokenUsage(input_tokens=1200, output_tokens=300)

    assert usage.input_tokens == 1200
    assert usage.output_tokens == 300


def test_token_usage_rejects_negative_input_tokens() -> None:
    with pytest.raises(ValueError, match="negative"):
        LlmTokenUsage(input_tokens=-1, output_tokens=0)


def test_token_usage_rejects_negative_output_tokens() -> None:
    with pytest.raises(ValueError, match="negative"):
        LlmTokenUsage(input_tokens=0, output_tokens=-1)


def test_request_repr_leaves_out_image_bytes_and_instructions() -> None:
    request = request_with(limits=RequestLimits())

    request_repr = repr(request)

    assert "page image bytes" not in request_repr
    assert INSTRUCTIONS not in request_repr


def test_request_rejects_schema_name_with_spaces() -> None:
    with pytest.raises(ValueError, match="schema name"):
        request_with(limits=RequestLimits(output_schema_name="page transcription"))


def test_request_rejects_zero_output_tokens() -> None:
    with pytest.raises(ValueError, match="max_output_tokens"):
        request_with(limits=RequestLimits(max_output_tokens=0))


def test_request_rejects_zero_timeout() -> None:
    with pytest.raises(ValueError, match="timeout_seconds"):
        request_with(limits=RequestLimits(timeout_seconds=0))

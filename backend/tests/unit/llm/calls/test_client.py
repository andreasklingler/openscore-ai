from dataclasses import dataclass

from app.llm.calls.client import ImageMediaType, LlmImage, LlmRequest, PromptVersion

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


def test_request_repr_leaves_out_image_bytes_and_instructions() -> None:
    request = request_with(limits=RequestLimits())

    request_repr = repr(request)

    assert "page image bytes" not in request_repr
    assert INSTRUCTIONS not in request_repr

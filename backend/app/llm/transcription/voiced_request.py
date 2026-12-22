"""Build the AI call that reads a page with two voices per staff: prompt v4 and schema 4.

Not live yet: the stage still sends prompt v3 until WP72 switches over. See "Prompt" in
docs/spec/modules/transcription.md.
"""

from app.domain.layout import PageLayout
from app.llm.client import ImageMediaType, LlmImage, LlmRequest, PromptVersion
from app.llm.prompt_files import load_prompt_instructions
from app.llm.transcription.page_layout_hint import voiced_layout_hint_from_page_layout
from app.llm.transcription.stage import PageTranscriptionRequest
from app.llm.transcription.voiced_output_schema import (
    VOICED_SCHEMA_NAME,
    voiced_page_json_schema,
)

VOICED_PROMPT_VERSION = PromptVersion("transcription/v4")
"""The prompt for two voices per staff and chords; it goes with output schema version 4."""


def voiced_llm_request_for_page(*, page_request: PageTranscriptionRequest) -> LlmRequest:
    """Build the request from the prompt, the page's layout if known, the schema and settings."""
    settings = page_request.settings
    return LlmRequest(
        model=settings.model,
        temperature=settings.temperature,
        reasoning_effort=settings.reasoning_effort,
        prompt_version=VOICED_PROMPT_VERSION,
        instructions=voiced_instructions(page_layout=page_request.page_layout),
        page_image=LlmImage(media_type=ImageMediaType.PNG, data=page_request.page_image_png),
        output_schema_name=VOICED_SCHEMA_NAME,
        output_json_schema=voiced_page_json_schema(),
        max_output_tokens=settings.max_output_tokens,
        timeout_seconds=settings.timeout_seconds,
    )


def voiced_instructions(*, page_layout: PageLayout | None) -> str:
    """Return prompt v4, followed by the layout hint when there is a usable layout."""
    prompt = load_prompt_instructions(prompt_version=VOICED_PROMPT_VERSION)
    layout_hint = voiced_layout_hint_from_page_layout(page_layout=page_layout)
    if layout_hint is None:
        return prompt
    return f"{prompt}\n{layout_hint}\n"

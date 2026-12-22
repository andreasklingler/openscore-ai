"""Build the AI call that reads a page with its marks: prompt v5 and schema 5.

See "Prompt" in docs/spec/modules/transcription.md.
"""

from app.domain.sheet.layout import PageLayout
from app.domain.sheet.reading_choice import ReadingChoice
from app.llm.client import ImageMediaType, LlmImage, LlmRequest, PromptVersion
from app.llm.prompt_files import load_prompt_instructions
from app.llm.transcription.marked_output_schema import (
    MARKED_PROMPT_VERSION,
    MARKED_SCHEMA_NAME,
    marked_page_json_schema,
)
from app.llm.transcription.page_layout_hint import page_hint
from app.llm.transcription.page_request import PageTranscriptionRequest

MARKED_PROMPT_VERSION_WITH_CHOICE = PromptVersion("transcription/v5+choice-v1")
"""Recorded for a reading that was also sent the user's confirmed staves."""


def marked_prompt_version(*, reading_choice: ReadingChoice | None) -> PromptVersion:
    """Name the prompt files a reading is asked with."""
    if reading_choice is None:
        return MARKED_PROMPT_VERSION
    return MARKED_PROMPT_VERSION_WITH_CHOICE


def marked_llm_request_for_page(*, page_request: PageTranscriptionRequest) -> LlmRequest:
    """Build the request from the prompt, the page's layout if known, the schema and settings."""
    settings = page_request.settings
    return LlmRequest(
        model=settings.model,
        temperature=settings.temperature,
        reasoning_effort=settings.reasoning_effort,
        prompt_version=marked_prompt_version(reading_choice=page_request.reading_choice),
        instructions=marked_instructions(
            page_layout=page_request.page_layout, reading_choice=page_request.reading_choice
        ),
        page_image=LlmImage(media_type=ImageMediaType.PNG, data=page_request.page_image_png),
        output_schema_name=MARKED_SCHEMA_NAME,
        output_json_schema=marked_page_json_schema(),
        max_output_tokens=settings.max_output_tokens,
        timeout_seconds=settings.timeout_seconds,
    )


def marked_instructions(
    *, page_layout: PageLayout | None, reading_choice: ReadingChoice | None = None
) -> str:
    """Return prompt v5, followed by the layout hint and the user's choice where there are any."""
    prompt = load_prompt_instructions(prompt_version=MARKED_PROMPT_VERSION)
    hint = page_hint(page_layout=page_layout, reading_choice=reading_choice)
    if hint is None:
        return prompt
    return f"{prompt}\n{hint}\n"

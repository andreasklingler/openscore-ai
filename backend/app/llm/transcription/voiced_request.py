"""Build the AI call that reads a page with two voices per staff.

Two formats ask for the same reading: the long one, prompt v4 with schema 4, and the short one,
prompt v6 with schema 8, whose answer is several times smaller (`short_answer_schema.py`).

See "Prompt" in docs/spec/modules/transcription.md.
"""

from app.domain.sheet.layout import PageLayout
from app.domain.sheet.reading_choice import ReadingChoice
from app.llm.client import ImageMediaType, LlmImage, LlmRequest, PromptVersion
from app.llm.prompt_files import load_prompt_instructions
from app.llm.transcription.page_layout_hint import only_system_hint, page_hint
from app.llm.transcription.page_request import PageTranscriptionRequest
from app.llm.transcription.settings import TranscriptionSettings
from app.llm.transcription.short_answer_schema import (
    SHORT_SCHEMA_NAME,
    SHORT_SCHEMA_VERSION,
    short_page_json_schema,
)
from app.llm.transcription.voiced_output_schema import (
    VOICED_SCHEMA_NAME,
    VOICED_SCHEMA_VERSION,
    voiced_page_json_schema,
)

VOICED_PROMPT_VERSION = PromptVersion("transcription/v4")
"""The prompt for two voices per staff and chords; it goes with output schema version 4."""

VOICED_PROMPT_VERSION_WITH_CHOICE = PromptVersion("transcription/v4+choice-v1")
"""Recorded for a reading that was also sent the user's confirmed staves."""


SHORT_PROMPT_VERSION = PromptVersion("transcription/v6")
"""The prompt for the short answer format; it goes with output schema version 8."""

SHORT_PROMPT_VERSION_WITH_CHOICE = PromptVersion("transcription/v6+choice-v1")


def voiced_prompt_version(
    *, reading_choice: ReadingChoice | None, short_answers: bool = False
) -> PromptVersion:
    """Name the prompt files a reading is asked with."""
    if reading_choice is None:
        return SHORT_PROMPT_VERSION if short_answers else VOICED_PROMPT_VERSION
    return SHORT_PROMPT_VERSION_WITH_CHOICE if short_answers else VOICED_PROMPT_VERSION_WITH_CHOICE


def transcription_schema_version(*, settings: TranscriptionSettings) -> int:
    """The version of the output schema a reading with these settings is asked with."""
    return SHORT_SCHEMA_VERSION if settings.short_answers else VOICED_SCHEMA_VERSION


def voiced_llm_request_for_page(*, page_request: PageTranscriptionRequest) -> LlmRequest:
    """Build the request from the prompt, the page's layout if known, the schema and settings."""
    settings = page_request.settings
    schema_name, schema = VOICED_SCHEMA_NAME, voiced_page_json_schema()
    if settings.short_answers:
        schema_name, schema = SHORT_SCHEMA_NAME, short_page_json_schema()
    return LlmRequest(
        model=settings.model,
        temperature=settings.temperature,
        reasoning_effort=settings.reasoning_effort,
        prompt_version=voiced_prompt_version(
            reading_choice=page_request.reading_choice, short_answers=settings.short_answers
        ),
        instructions=_instructions_for_page(page_request),
        page_image=LlmImage(media_type=ImageMediaType.PNG, data=page_request.page_image_png),
        output_schema_name=schema_name,
        output_json_schema=schema,
        max_output_tokens=settings.max_output_tokens,
        timeout_seconds=settings.timeout_seconds,
    )


def _instructions_for_page(page_request: PageTranscriptionRequest) -> str:
    """The prompt with the page's hints, and which system to read when only one is asked for."""
    instructions = voiced_instructions(
        page_layout=page_request.page_layout,
        reading_choice=page_request.reading_choice,
        short_answers=page_request.settings.short_answers,
    )
    if page_request.only_system is None:
        return instructions
    return f"{instructions}\n{only_system_hint(page_request.only_system)}\n"


def voiced_instructions(
    *,
    page_layout: PageLayout | None,
    reading_choice: ReadingChoice | None = None,
    short_answers: bool = False,
) -> str:
    """Return the prompt, followed by the layout hint and the user's choice where there are any."""
    prompt_version = SHORT_PROMPT_VERSION if short_answers else VOICED_PROMPT_VERSION
    prompt = load_prompt_instructions(prompt_version=prompt_version)
    hint = page_hint(page_layout=page_layout, reading_choice=reading_choice)
    if hint is None:
        return prompt
    return f"{prompt}\n{hint}\n"

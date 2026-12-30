"""Build the AI call that adds the sung words to a page's notes.

The prompt is lyrics/v1, or lyrics/v2 for short answers.

The call gets the page image, a list of the notes already read and the language of the text, so
it only has to say which syllable is sung where.
"""

from dataclasses import dataclass

from app.domain.jobs.content_hash import ContentHash
from app.domain.sheet.sheet_survey import LyricsLanguage
from app.llm.calls.client import ImageMediaType, LlmImage, LlmRequest, PromptVersion
from app.llm.calls.prompt_files import load_prompt_instructions
from app.llm.transcription.lyrics.lyrics_output_schema import (
    LYRICS_SCHEMA_NAME,
    LYRICS_SCHEMA_VERSION,
    lyrics_page_json_schema,
)
from app.llm.transcription.lyrics.short_lyrics_schema import (
    SHORT_LYRICS_SCHEMA_NAME,
    SHORT_LYRICS_SCHEMA_VERSION,
    short_lyrics_page_json_schema,
)
from app.llm.transcription.marks.marks_request import notes_listing
from app.llm.transcription.notes.page_request import PageTranscriptionRequest
from app.llm.transcription.notes.settings import TranscriptionSettings
from app.llm.transcription.schemas.voiced_output_schema import VoicedPageOutput

LYRICS_PROMPT_VERSION = PromptVersion("lyrics/v1")
SHORT_LYRICS_PROMPT_VERSION = PromptVersion("lyrics/v2")
"""The prompt for the short answer format; it goes with lyrics schema version 2."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SungPage:
    """The page the words are read for.

    Attributes:
        image_hash: The content hash of the page image.
        notes: The reading of the notes.
        lyrics_language: The language of the words, if it is known.
    """

    image_hash: ContentHash
    notes: VoicedPageOutput
    lyrics_language: LyricsLanguage | None


def lyrics_prompt_version(settings: TranscriptionSettings) -> PromptVersion:
    """Name the lyrics prompt of a reading with these settings."""
    return SHORT_LYRICS_PROMPT_VERSION if settings.short_marks_and_lyrics else LYRICS_PROMPT_VERSION


def lyrics_schema_version(settings: TranscriptionSettings) -> int:
    """The version of the lyrics schema a reading with these settings is asked with."""
    return SHORT_LYRICS_SCHEMA_VERSION if settings.short_marks_and_lyrics else LYRICS_SCHEMA_VERSION


def lyrics_prompt_addition(page: SungPage) -> str:
    """What the call adds to the prompt: the language of the words, if known, and the notes."""
    listing = notes_listing(page.notes)
    if page.lyrics_language is None:
        return f"{listing}\n"
    return f"The words are in {page.lyrics_language.value}.\n\n{listing}\n"


def lyrics_llm_request_for_page(
    *, page_request: PageTranscriptionRequest, page: SungPage
) -> LlmRequest:
    """Build the request from the prompt, the notes, the schema and the settings."""
    settings = page_request.settings
    prompt_version = lyrics_prompt_version(settings)
    prompt = load_prompt_instructions(prompt_version=prompt_version)
    addition = lyrics_prompt_addition(page)
    schema_name, schema = LYRICS_SCHEMA_NAME, lyrics_page_json_schema()
    if settings.short_marks_and_lyrics:
        schema_name, schema = SHORT_LYRICS_SCHEMA_NAME, short_lyrics_page_json_schema()
    return LlmRequest(
        model=settings.model,
        temperature=settings.temperature,
        reasoning_effort=settings.reasoning_effort,
        prompt_version=prompt_version,
        instructions=f"{prompt}\n{addition}",
        page_image=LlmImage(media_type=ImageMediaType.PNG, data=page_request.page_image_png),
        output_schema_name=schema_name,
        output_json_schema=schema,
        max_output_tokens=settings.max_output_tokens,
        timeout_seconds=settings.timeout_seconds,
    )

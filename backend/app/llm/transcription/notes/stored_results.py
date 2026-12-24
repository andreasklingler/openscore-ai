"""Conversions between the stage's `StoredTranscription` and the stored `TranscriptionRecord`.

The transcription service builds the cache key with `multi_staff_cache_key`, looks it up, and
on a hit turns the record back into a `StoredTranscription`. After a new call it turns the
result into a record and saves it. See "What is stored" in docs/spec/modules/transcription.md.
"""

from dataclasses import dataclass

from app.domain.jobs.content_hash import (
    ContentHash,
)
from app.domain.jobs.stored_transcriptions import (
    TranscriptionCacheKey,
    TranscriptionRecord,
)
from app.domain.sheet.layout import (
    PageLayout,
)
from app.domain.sheet.reading_choice import (
    ReadingChoice,
)
from app.domain.sheet.system_selection import (
    SystemToRead,
)
from app.llm.calls.call_provenance import (
    LlmCallProvenance,
)
from app.llm.calls.client import (
    LlmProvider,
    PromptVersion,
)
from app.llm.calls.errors import (
    StoredResultMismatchError,
)
from app.llm.calls.reasoning_effort import (
    reasoning_effort_name,
)
from app.llm.transcription.notes.page_layout_hint import (
    voiced_layout_hint_hash,
)
from app.llm.transcription.notes.settings import (
    TranscriptionSettings,
)
from app.llm.transcription.notes.stage import (
    PageAnswer,
    StoredTranscription,
    page_output_from_text,
    short_page_answer_from_text,
)
from app.llm.transcription.notes.voiced_request import (
    transcription_schema_version,
    voiced_prompt_version,
)
from app.llm.transcription.schemas.short_answer_schema import (
    SHORT_SCHEMA_VERSION,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    VOICED_SCHEMA_VERSION,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class PageImageWithLayout:
    """The page a multi-staff reading is asked for: its image and the layout sent with it.

    Attributes:
        image_hash: The content hash of the page image.
        page_layout: The layout the prompt states, or None when the page is read without one.
        reading_choice: The confirmed choice the prompt states, or None.
    """

    image_hash: ContentHash
    page_layout: PageLayout | None
    reading_choice: ReadingChoice | None = None
    only_system: SystemToRead | None = None


def multi_staff_cache_key(
    *, page: PageImageWithLayout, settings: TranscriptionSettings, provider: LlmProvider
) -> TranscriptionCacheKey:
    """Build the key of reading this page with the multi-staff prompt, schema and layout hint.

    Reading a page and finding its stored result again for a page retry both use this key.

    Args:
        page: The page image and the layout stated in the prompt.
        settings: The model, temperature and reasoning effort the stage will send.
        provider: The provider of the client the stage will call.
    """
    return TranscriptionCacheKey(
        image_hash=page.image_hash,
        provider=provider.value,
        model=settings.model,
        temperature=settings.temperature,
        prompt_version=voiced_prompt_version(reading_choice=page.reading_choice, settings=settings),
        schema_version=transcription_schema_version(settings=settings),
        reasoning_effort=reasoning_effort_name(reasoning_effort=settings.reasoning_effort),
        layout_hint_hash=voiced_layout_hint_hash(
            page_layout=page.page_layout,
            reading_choice=page.reading_choice,
            only_system=page.only_system,
        ),
    )


def transcription_record_from_result(
    *, cache_key: TranscriptionCacheKey, result: StoredTranscription
) -> TranscriptionRecord:
    """Turn a new stage result into the record that is saved under `cache_key`.

    Raises:
        StoredResultMismatchError: If the result's provider, model, prompt version or schema
            version differs from the key's.
    """
    _require_result_matches_key(cache_key=cache_key, result=result)
    provenance = result.provenance
    return TranscriptionRecord(
        cache_key=cache_key,
        output_json=(result.short_answer or result.output).model_dump_json(),
        called_at=provenance.timestamp,
        input_tokens=provenance.input_tokens,
        output_tokens=provenance.output_tokens,
        call_duration_seconds=provenance.call_duration_seconds,
    )


def transcription_result_from_record(*, record: TranscriptionRecord) -> StoredTranscription:
    """Turn a stored record back into the stage result, validating the stored output.

    Stored data is boundary data, so the output goes through the same validation as a fresh
    AI answer.

    Raises:
        StoredResultMismatchError: If the record follows another schema version.
        ValueError: If the stored provider is not one we know.
        InvalidLlmOutputError: If the stored output does not match the page schema or does
            not convert into a page of the score model.
    """
    cache_key = record.cache_key
    answer = _page_answer_from_record(record)
    provenance = LlmCallProvenance(
        provider=LlmProvider(cache_key.provider),
        model=cache_key.model,
        prompt_version=PromptVersion(cache_key.prompt_version),
        timestamp=record.called_at,
        input_tokens=record.input_tokens,
        output_tokens=record.output_tokens,
        call_duration_seconds=record.call_duration_seconds,
    )
    return StoredTranscription(
        output=answer.output,
        schema_version=cache_key.schema_version,
        provenance=provenance,
        short_answer=answer.short_answer,
    )


def _page_answer_from_record(record: TranscriptionRecord) -> PageAnswer:
    """Validate the stored output in the format its schema version names."""
    schema_version = record.cache_key.schema_version
    if schema_version == VOICED_SCHEMA_VERSION:
        return PageAnswer(output=page_output_from_text(record.output_json), short_answer=None)
    if schema_version == SHORT_SCHEMA_VERSION:
        return short_page_answer_from_text(record.output_json)
    message = (
        f"The record follows schema version {schema_version}, not one of the current "
        f"{VOICED_SCHEMA_VERSION} and {SHORT_SCHEMA_VERSION}."
    )
    raise StoredResultMismatchError(message)


def _require_result_matches_key(
    *, cache_key: TranscriptionCacheKey, result: StoredTranscription
) -> None:
    """Raise `StoredResultMismatchError` naming each part where result and key differ.

    The temperature, reasoning effort and layout hint are not in the provenance, so they cannot
    be compared.
    """
    provenance = result.provenance
    result_and_key_parts = {
        "provider": (provenance.provider.value, cache_key.provider),
        "model": (provenance.model, cache_key.model),
        "prompt_version": (provenance.prompt_version, cache_key.prompt_version),
        "schema_version": (result.schema_version, cache_key.schema_version),
    }
    mismatches = [
        f"{part_name}: result {result_part}, key {key_part}"
        for part_name, (result_part, key_part) in result_and_key_parts.items()
        if result_part != key_part
    ]
    if mismatches:
        message = f"The result does not match the cache key ({'; '.join(mismatches)})."
        raise StoredResultMismatchError(message)

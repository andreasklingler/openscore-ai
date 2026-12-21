"""Conversions between the stage's `StoredTranscription` and the stored `TranscriptionRecord`.

The transcription service builds the cache key with `transcription_cache_key`, looks it up, and
on a hit turns the record back into a `StoredTranscription`. After a new call it turns the
result into a record and saves it. See "What is stored" in docs/spec/modules/transcription.md.
"""

from dataclasses import dataclass

from app.domain.content_hash import ContentHash
from app.domain.layout import PageLayout
from app.domain.stored_transcriptions import TranscriptionCacheKey, TranscriptionRecord
from app.llm.call_provenance import LlmCallProvenance
from app.llm.client import LlmProvider, PromptVersion, ReasoningEffort
from app.llm.transcription.multi_staff_output_schema import MULTI_STAFF_SCHEMA_VERSION
from app.llm.transcription.output_schema import PAGE_TRANSCRIPTION_SCHEMA_VERSION
from app.llm.transcription.page_layout_hint import layout_hint_hash
from app.llm.transcription.settings import TranscriptionSettings
from app.llm.transcription.stage import (
    MULTI_STAFF_PROMPT_VERSION,
    TRANSCRIPTION_PROMPT_VERSION,
    StoredTranscription,
    page_output_from_text,
)


class StoredResultMismatchError(ValueError):
    """A result and a cache key disagree, or a record follows another schema version.

    Both mean a caller bug: a result is stored under the key it was asked with, and records
    are only looked up with the current schema version.
    """


@dataclass(frozen=True, slots=True, kw_only=True)
class PageImageWithLayout:
    """The page a multi-staff reading is asked for: its image and the layout sent with it.

    Attributes:
        image_hash: The content hash of the page image.
        page_layout: The layout the prompt states, or None when the page is read without one.
    """

    image_hash: ContentHash
    page_layout: PageLayout | None


def transcription_cache_key(
    *, image_hash: ContentHash, settings: TranscriptionSettings, provider: LlmProvider
) -> TranscriptionCacheKey:
    """Build the key of reading this page image now, with the current prompt and schema.

    Args:
        image_hash: The content hash of the page image.
        settings: The model, temperature and reasoning effort the stage will send.
        provider: The provider of the client the stage will call.
    """
    return TranscriptionCacheKey(
        image_hash=image_hash,
        provider=provider.value,
        model=settings.model,
        temperature=settings.temperature,
        prompt_version=TRANSCRIPTION_PROMPT_VERSION,
        schema_version=PAGE_TRANSCRIPTION_SCHEMA_VERSION,
        reasoning_effort=reasoning_effort_name(reasoning_effort=settings.reasoning_effort),
    )


def multi_staff_cache_key(
    *, page: PageImageWithLayout, settings: TranscriptionSettings, provider: LlmProvider
) -> TranscriptionCacheKey:
    """Build the key of reading this page with the multi-staff prompt, schema and layout hint.

    Built beside `transcription_cache_key`, which stays live until the pipeline switches to
    parts. Reading a page and retrying one must both use this key from then on.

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
        prompt_version=MULTI_STAFF_PROMPT_VERSION,
        schema_version=MULTI_STAFF_SCHEMA_VERSION,
        reasoning_effort=reasoning_effort_name(reasoning_effort=settings.reasoning_effort),
        layout_hint_hash=layout_hint_hash(page_layout=page.page_layout),
    )


def reasoning_effort_name(*, reasoning_effort: ReasoningEffort | None) -> str | None:
    """Name the effort as the key stores it, or None when no effort is sent."""
    if reasoning_effort is None:
        return None
    return reasoning_effort.value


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
        output_json=result.output.model_dump_json(),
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
    if cache_key.schema_version != PAGE_TRANSCRIPTION_SCHEMA_VERSION:
        message = (
            f"The record follows schema version {cache_key.schema_version}, "
            f"not the current {PAGE_TRANSCRIPTION_SCHEMA_VERSION}."
        )
        raise StoredResultMismatchError(message)
    output = page_output_from_text(output_text=record.output_json)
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
        output=output, schema_version=cache_key.schema_version, provenance=provenance
    )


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

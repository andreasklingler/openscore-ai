"""Store lyrics answers and find them again.

The key holds a hash of the note list and language the AI was given, so words are never put on
other notes than the ones they were read for.
"""

from app.domain.jobs.content_hash import (
    content_hash_of_bytes,
)
from app.domain.jobs.stored_transcriptions import (
    TranscriptionCacheKey,
    TranscriptionRecord,
)
from app.llm.calls.call_provenance import (
    LlmCallProvenance,
)
from app.llm.calls.client import (
    LlmProvider,
    PromptVersion,
)
from app.llm.calls.reasoning_effort import (
    reasoning_effort_name,
)
from app.llm.calls.stage_call import (
    validated_output_from_text,
)
from app.llm.transcription.lyrics.lyrics_output_schema import (
    LYRICS_SCHEMA_VERSION,
    LyricsPageOutput,
)
from app.llm.transcription.lyrics.lyrics_request import (
    LYRICS_PROMPT_VERSION,
    SungPage,
    lyrics_prompt_addition,
)
from app.llm.transcription.lyrics.lyrics_stage import (
    PageLyrics,
)
from app.llm.transcription.notes.settings import (
    TranscriptionSettings,
)


def lyrics_cache_key(
    *, page: SungPage, settings: TranscriptionSettings, provider: LlmProvider
) -> TranscriptionCacheKey:
    """Build the key of reading the words of this page for these notes."""
    addition = lyrics_prompt_addition(page)
    return TranscriptionCacheKey(
        image_hash=page.image_hash,
        provider=provider.value,
        model=settings.model,
        temperature=settings.temperature,
        prompt_version=LYRICS_PROMPT_VERSION,
        schema_version=LYRICS_SCHEMA_VERSION,
        reasoning_effort=reasoning_effort_name(reasoning_effort=settings.reasoning_effort),
        # What the call adds to its prompt takes the place of the layout hint.
        layout_hint_hash=content_hash_of_bytes(addition.encode()),
    )


def record_from_lyrics(
    *, cache_key: TranscriptionCacheKey, lyrics: PageLyrics
) -> TranscriptionRecord:
    """Turn a new lyrics answer into the record that is saved under `cache_key`."""
    provenance = lyrics.provenance
    return TranscriptionRecord(
        cache_key=cache_key,
        output_json=lyrics.output.model_dump_json(),
        called_at=provenance.timestamp,
        input_tokens=provenance.input_tokens,
        output_tokens=provenance.output_tokens,
        call_duration_seconds=provenance.call_duration_seconds,
    )


def lyrics_from_record(*, record: TranscriptionRecord) -> PageLyrics:
    """Turn a stored record back into the lyrics, validating the stored output.

    Raises:
        InvalidLlmOutputError: If the stored output does not match the schema.
    """
    cache_key = record.cache_key
    provenance = LlmCallProvenance(
        provider=LlmProvider(cache_key.provider),
        model=cache_key.model,
        prompt_version=PromptVersion(cache_key.prompt_version),
        timestamp=record.called_at,
        input_tokens=record.input_tokens,
        output_tokens=record.output_tokens,
        call_duration_seconds=record.call_duration_seconds,
    )
    output = validated_output_from_text(
        output_text=record.output_json, output_model=LyricsPageOutput
    )
    return PageLyrics(output=output, provenance=provenance)

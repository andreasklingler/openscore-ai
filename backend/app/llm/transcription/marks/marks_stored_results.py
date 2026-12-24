"""Store marks answers and find them again.

The key holds a hash of the note list the AI was given, so marks are never put on other notes
than the ones they were read for.
"""

from dataclasses import dataclass

from app.domain.jobs.content_hash import (
    ContentHash,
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
from app.llm.transcription.marks.marks_output_schema import (
    MARKS_SCHEMA_VERSION,
    MarksPageOutput,
)
from app.llm.transcription.marks.marks_request import (
    MARKS_PROMPT_VERSION,
    notes_listing,
)
from app.llm.transcription.marks.marks_stage import (
    PageMarks,
)
from app.llm.transcription.notes.settings import (
    TranscriptionSettings,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    VoicedPageOutput,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class NotesOfPage:
    """The notes read on one page, which the marks are read for.

    Attributes:
        image_hash: The content hash of the page image.
        notes: The reading of the notes.
    """

    image_hash: ContentHash
    notes: VoicedPageOutput


def marks_cache_key(
    *, page: NotesOfPage, settings: TranscriptionSettings, provider: LlmProvider
) -> TranscriptionCacheKey:
    """Build the key of reading the marks of this page for these notes."""
    return TranscriptionCacheKey(
        image_hash=page.image_hash,
        provider=provider.value,
        model=settings.model,
        temperature=settings.temperature,
        prompt_version=MARKS_PROMPT_VERSION,
        schema_version=MARKS_SCHEMA_VERSION,
        reasoning_effort=reasoning_effort_name(reasoning_effort=settings.reasoning_effort),
        # The note list takes the place of the layout hint: it is what this call adds to its
        # prompt.
        layout_hint_hash=content_hash_of_bytes(notes_listing(page.notes).encode()),
    )


def record_from_marks(*, cache_key: TranscriptionCacheKey, marks: PageMarks) -> TranscriptionRecord:
    """Turn a new marks answer into the record that is saved under `cache_key`."""
    provenance = marks.provenance
    return TranscriptionRecord(
        cache_key=cache_key,
        output_json=marks.output.model_dump_json(),
        called_at=provenance.timestamp,
        input_tokens=provenance.input_tokens,
        output_tokens=provenance.output_tokens,
        call_duration_seconds=provenance.call_duration_seconds,
    )


def marks_from_record(*, record: TranscriptionRecord) -> PageMarks:
    """Turn a stored record back into the marks, validating the stored output.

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
        output_text=record.output_json, output_model=MarksPageOutput
    )
    return PageMarks(output=output, provenance=provenance)

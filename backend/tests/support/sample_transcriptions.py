"""Stored transcription keys and records for tests of storage and the transcription stage."""

from datetime import UTC, datetime

from app.domain.jobs.content_hash import (
    ContentHash,
)
from app.domain.jobs.stored_transcriptions import (
    TranscriptionCacheKey,
    TranscriptionRecord,
)

CALLED_AT = datetime(2026, 12, 20, 21, 30, tzinfo=UTC)
# A page with no staves: valid against the page schema, so tests can reach later checks.
SAMPLE_OUTPUT_JSON = '{"title":null,"composer":null,"date_text":null,"staves":[]}'
SAMPLE_INPUT_TOKENS = 1200
SAMPLE_OUTPUT_TOKENS = 340


def sample_cache_key(*, temperature: float | None = 0.0) -> TranscriptionCacheKey:
    return TranscriptionCacheKey(
        image_hash=ContentHash(sha256_hex="c" * 64),
        provider="openai",
        model="gpt-test",
        temperature=temperature,
        prompt_version="transcription/v1",
        schema_version=1,
    )


def sample_record(*, cache_key: TranscriptionCacheKey) -> TranscriptionRecord:
    return TranscriptionRecord(
        cache_key=cache_key,
        output_json=SAMPLE_OUTPUT_JSON,
        called_at=CALLED_AT,
        input_tokens=SAMPLE_INPUT_TOKENS,
        output_tokens=SAMPLE_OUTPUT_TOKENS,
    )

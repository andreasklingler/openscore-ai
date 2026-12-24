"""Find and save stored AI transcriptions in the `stored_transcriptions` table.

The repository keeps the AI output as JSON text and never parses it: the transcription stage
validates it on the way back, so `storage` never imports `llm` (see "What is stored" in
docs/spec/modules/transcription.md). It flushes but never commits, like the other repositories.
"""

import json

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.jobs.content_hash import (
    ContentHash,
)
from app.domain.jobs.stored_transcriptions import (
    TranscriptionAlreadyStoredError,
    TranscriptionCacheKey,
    TranscriptionRecord,
)
from app.storage.engine.tables import (
    StoredTranscriptionRow,
)


class StoredTranscriptionRepository:
    """Finds and saves stored transcriptions. Flushes, but never commits: the caller does.

    When a save raises `TranscriptionAlreadyStoredError`, the caller must roll back the session,
    because the failed insert may have ended its transaction.
    """

    def __init__(self, *, session: Session) -> None:
        """Use `session` for every query."""
        self._session = session

    def find_transcription(self, cache_key: TranscriptionCacheKey) -> TranscriptionRecord | None:
        """Return the stored answer for exactly this key, or None if the AI never answered it."""
        row = self._session.get(StoredTranscriptionRow, cache_key_text(cache_key))
        if row is None:
            return None
        return _record_from_row(row)

    def save_transcription(self, record: TranscriptionRecord) -> None:
        """Store a new answer under its key.

        Raises:
            TranscriptionAlreadyStoredError: If the key already has an answer.
        """
        row = _row_from_record(record)
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as error:
            # The cache key is the primary key, so this is the only constraint an insert breaks.
            raise TranscriptionAlreadyStoredError(_already_stored_message(record=record)) from error


def cache_key_text(cache_key: TranscriptionCacheKey) -> str:
    """Write the key as canonical JSON text: the same key always gives the same text.

    Keys are sorted and the temperature is written as a float, so `0` and `0.0` give one text.
    The reasoning effort and the layout hint's hash are written only when they were sent, so the
    keys stored before they existed keep their text and are still found.
    """
    temperature = None if cache_key.temperature is None else float(cache_key.temperature)
    key_parts: dict[str, str | float | int | None] = {
        "image_sha256": cache_key.image_hash.sha256_hex,
        "provider": cache_key.provider,
        "model": cache_key.model,
        "temperature": temperature,
        "prompt_version": cache_key.prompt_version,
        "schema_version": cache_key.schema_version,
    }
    if cache_key.reasoning_effort is not None:
        key_parts["reasoning_effort"] = cache_key.reasoning_effort
    if cache_key.layout_hint_hash is not None:
        key_parts["layout_hint_sha256"] = cache_key.layout_hint_hash.sha256_hex
    return json.dumps(key_parts, sort_keys=True, separators=(",", ":"))


def _row_from_record(record: TranscriptionRecord) -> StoredTranscriptionRow:
    """Build the table row for a record."""
    cache_key = record.cache_key
    layout_hint_hash = cache_key.layout_hint_hash
    layout_hint_sha256 = None if layout_hint_hash is None else layout_hint_hash.sha256_hex
    return StoredTranscriptionRow(
        cache_key=cache_key_text(cache_key),
        image_sha256=cache_key.image_hash.sha256_hex,
        provider=cache_key.provider,
        model=cache_key.model,
        temperature=cache_key.temperature,
        prompt_version=cache_key.prompt_version,
        schema_version=cache_key.schema_version,
        reasoning_effort=cache_key.reasoning_effort,
        layout_hint_sha256=layout_hint_sha256,
        output_json=record.output_json,
        called_at=record.called_at,
        input_tokens=record.input_tokens,
        output_tokens=record.output_tokens,
        call_duration_seconds=record.call_duration_seconds,
    )


def _record_from_row(row: StoredTranscriptionRow) -> TranscriptionRecord:
    """Turn a `stored_transcriptions` row back into a record; the JSON stays unparsed."""
    layout_hint_sha256 = row.layout_hint_sha256
    layout_hint_hash = (
        None if layout_hint_sha256 is None else ContentHash(sha256_hex=layout_hint_sha256)
    )
    cache_key = TranscriptionCacheKey(
        image_hash=ContentHash(sha256_hex=row.image_sha256),
        provider=row.provider,
        model=row.model,
        temperature=row.temperature,
        prompt_version=row.prompt_version,
        schema_version=row.schema_version,
        reasoning_effort=row.reasoning_effort,
        layout_hint_hash=layout_hint_hash,
    )
    return TranscriptionRecord(
        cache_key=cache_key,
        output_json=row.output_json,
        called_at=row.called_at,
        input_tokens=row.input_tokens,
        output_tokens=row.output_tokens,
        call_duration_seconds=row.call_duration_seconds,
    )


def _already_stored_message(*, record: TranscriptionRecord) -> str:
    """Name the image and model of a duplicate save, never the output."""
    cache_key = record.cache_key
    return (
        f"A transcription of image {cache_key.image_hash.sha256_hex} by {cache_key.provider} "
        f"{cache_key.model} with prompt {cache_key.prompt_version} is already stored."
    )

"""Find and save stored sheet surveys in the `stored_surveys` table.

The repository keeps the AI output as JSON text and never parses it: the survey stage validates
it on the way back, so `storage` never imports `llm` (see "What is stored" in
docs/spec/modules/survey.md). It flushes but never commits, like the other repositories.
"""

import json

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.jobs.content_hash import (
    ContentHash,
)
from app.domain.jobs.stored_surveys import (
    SurveyAlreadyStoredError,
    SurveyCacheKey,
    SurveyRecord,
)
from app.storage.engine.tables import (
    StoredSurveyRow,
)


class StoredSurveyRepository:
    """Finds and saves stored surveys. Flushes, but never commits: the caller does.

    When a save raises `SurveyAlreadyStoredError`, the caller must roll back the session,
    because the failed insert may have ended its transaction.
    """

    def __init__(self, *, session: Session) -> None:
        """Use `session` for every query."""
        self._session = session

    def find_survey(self, cache_key: SurveyCacheKey) -> SurveyRecord | None:
        """Return the stored answer for exactly this key, or None if the AI never answered it."""
        row = self._session.get(StoredSurveyRow, survey_key_text(cache_key))
        if row is None:
            return None
        return _record_from_row(row)

    def find_survey_by_key_text(self, survey_key: str) -> SurveyRecord | None:
        """Return the record stored under this key text, as a job refers to it."""
        row = self._session.get(StoredSurveyRow, survey_key)
        if row is None:
            return None
        return _record_from_row(row)

    def save_survey(self, record: SurveyRecord) -> None:
        """Store a new answer under its key.

        Raises:
            SurveyAlreadyStoredError: If the key already has an answer.
        """
        self._session.add(_row_from_record(record))
        try:
            self._session.flush()
        except IntegrityError as error:
            # The survey key is the primary key, so this is the only constraint an insert breaks.
            raise SurveyAlreadyStoredError(_already_stored_message(record=record)) from error


def survey_key_text(cache_key: SurveyCacheKey) -> str:
    """Write the key as canonical JSON text: the same key always gives the same text.

    Parts are sorted by name and the temperature is written as a float, so `0` and `0.0` give
    one text. A temperature or reasoning effort that was not sent is written as null.
    """
    temperature = None if cache_key.temperature is None else float(cache_key.temperature)
    key_parts: dict[str, str | float | int | None] = {
        "image_sha256": cache_key.image_hash.sha256_hex,
        "provider": cache_key.provider,
        "model": cache_key.model,
        "temperature": temperature,
        "prompt_version": cache_key.prompt_version,
        "schema_version": cache_key.schema_version,
        "reasoning_effort": cache_key.reasoning_effort,
    }
    return json.dumps(key_parts, sort_keys=True, separators=(",", ":"))


def _row_from_record(record: SurveyRecord) -> StoredSurveyRow:
    """Build the table row for a record."""
    cache_key = record.cache_key
    return StoredSurveyRow(
        survey_key=survey_key_text(cache_key),
        image_sha256=cache_key.image_hash.sha256_hex,
        provider=cache_key.provider,
        model=cache_key.model,
        temperature=cache_key.temperature,
        prompt_version=cache_key.prompt_version,
        schema_version=cache_key.schema_version,
        reasoning_effort=cache_key.reasoning_effort,
        output_json=record.output_json,
        called_at=record.called_at,
        input_tokens=record.input_tokens,
        output_tokens=record.output_tokens,
        call_duration_seconds=record.call_duration_seconds,
    )


def _record_from_row(row: StoredSurveyRow) -> SurveyRecord:
    """Turn a `stored_surveys` row back into a record; the JSON stays unparsed."""
    cache_key = SurveyCacheKey(
        image_hash=ContentHash(sha256_hex=row.image_sha256),
        provider=row.provider,
        model=row.model,
        temperature=row.temperature,
        prompt_version=row.prompt_version,
        schema_version=row.schema_version,
        reasoning_effort=row.reasoning_effort,
    )
    return SurveyRecord(
        cache_key=cache_key,
        output_json=row.output_json,
        called_at=row.called_at,
        input_tokens=row.input_tokens,
        output_tokens=row.output_tokens,
        call_duration_seconds=row.call_duration_seconds,
    )


def _already_stored_message(*, record: SurveyRecord) -> str:
    """Name the image and model of a duplicate save, never the output."""
    cache_key = record.cache_key
    return (
        f"A survey of image {cache_key.image_hash.sha256_hex} by {cache_key.provider} "
        f"{cache_key.model} with prompt {cache_key.prompt_version} is already stored."
    )

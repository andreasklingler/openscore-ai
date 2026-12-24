from dataclasses import replace

import pytest

from app.domain.jobs.content_hash import ContentHash
from app.domain.jobs.stored_transcriptions import TranscriptionCacheKey
from app.llm.calls.call_provenance import LlmCallProvenance
from app.llm.calls.client import LlmProvider, ReasoningEffort
from app.llm.calls.errors import InvalidLlmOutputError, StoredResultMismatchError
from app.llm.transcription.notes.settings import TranscriptionSettings
from app.llm.transcription.notes.stage import StoredTranscription
from app.llm.transcription.notes.stored_results import (
    PageImageWithLayout,
    multi_staff_cache_key,
    transcription_record_from_result,
    transcription_result_from_record,
)
from app.llm.transcription.notes.voiced_request import VOICED_PROMPT_VERSION
from app.llm.transcription.schemas.voiced_output_schema import VOICED_SCHEMA_VERSION
from tests.support.sample_transcriptions import (
    CALLED_AT,
    SAMPLE_INPUT_TOKENS,
    SAMPLE_OUTPUT_TOKENS,
    sample_cache_key,
    sample_record,
)
from tests.unit.llm.transcription.sample_voiced_outputs import (
    sample_one_note_voiced_page,
    validated_voiced,
)

PAGE_WITHOUT_LAYOUT = PageImageWithLayout(
    image_hash=ContentHash(sha256_hex="c" * 64), page_layout=None
)


def current_cache_key(*, temperature: float | None = 0.0) -> TranscriptionCacheKey:
    """The sample key with the current prompt and schema versions, which records must carry."""
    return replace(
        sample_cache_key(temperature=temperature),
        prompt_version=VOICED_PROMPT_VERSION,
        schema_version=VOICED_SCHEMA_VERSION,
    )


def transcription_settings(*, temperature: float | None) -> TranscriptionSettings:
    return TranscriptionSettings(
        model="gpt-test",
        temperature=temperature,
        max_output_tokens=4000,
        timeout_seconds=60,
        max_attempts=3,
        retry_base_delay_seconds=0,
    )


def stage_result() -> StoredTranscription:
    provenance = LlmCallProvenance(
        provider=LlmProvider.OPENAI,
        model="gpt-test",
        prompt_version=VOICED_PROMPT_VERSION,
        timestamp=CALLED_AT,
        input_tokens=SAMPLE_INPUT_TOKENS,
        output_tokens=SAMPLE_OUTPUT_TOKENS,
    )
    return StoredTranscription(
        output=validated_voiced(sample_one_note_voiced_page()),
        schema_version=VOICED_SCHEMA_VERSION,
        provenance=provenance,
    )


def test_cache_key_holds_image_settings_provider_prompt_and_schema() -> None:
    cache_key = multi_staff_cache_key(
        page=PAGE_WITHOUT_LAYOUT,
        settings=transcription_settings(temperature=0.0),
        provider=LlmProvider.OPENAI,
    )

    assert cache_key == current_cache_key(temperature=0.0)


def test_cache_key_names_the_reasoning_effort_sent() -> None:
    settings = replace(
        transcription_settings(temperature=None), reasoning_effort=ReasoningEffort.LOW
    )

    cache_key = multi_staff_cache_key(
        page=PAGE_WITHOUT_LAYOUT, settings=settings, provider=LlmProvider.OPENAI
    )

    assert cache_key.reasoning_effort == "low"


def test_cache_key_leaves_out_a_reasoning_effort_not_sent() -> None:
    cache_key = multi_staff_cache_key(
        page=PAGE_WITHOUT_LAYOUT,
        settings=transcription_settings(temperature=None),
        provider=LlmProvider.OPENAI,
    )

    assert cache_key.reasoning_effort is None


def test_result_survives_the_trip_through_a_record() -> None:
    result = stage_result()

    record = transcription_record_from_result(cache_key=current_cache_key(), result=result)
    result_read_back = transcription_result_from_record(record=record)

    assert result_read_back == result


@pytest.mark.parametrize(
    ("field_name", "other_value"),
    [
        ("provider", "other-provider"),
        ("model", "gpt-other"),
        ("prompt_version", "transcription/other"),
        ("schema_version", 99),
    ],
)
def test_result_is_not_stored_under_a_key_it_was_not_asked_with(
    field_name: str, other_value: object
) -> None:
    other_key = replace(current_cache_key(), **{field_name: other_value})

    with pytest.raises(StoredResultMismatchError, match=field_name):
        transcription_record_from_result(cache_key=other_key, result=stage_result())


def test_record_of_another_schema_version_is_not_read() -> None:
    old_key = replace(current_cache_key(), schema_version=VOICED_SCHEMA_VERSION + 1)
    record = sample_record(cache_key=old_key)

    with pytest.raises(StoredResultMismatchError, match="schema version"):
        transcription_result_from_record(record=record)


def test_stored_output_that_breaks_the_schema_is_rejected() -> None:
    record = replace(sample_record(cache_key=current_cache_key()), output_json='{"staves": 3}')

    with pytest.raises(InvalidLlmOutputError):
        transcription_result_from_record(record=record)

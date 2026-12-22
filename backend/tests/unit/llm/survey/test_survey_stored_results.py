from dataclasses import replace

import pytest

from app.domain.content_hash import ContentHash
from app.llm.call_provenance import LlmCallProvenance
from app.llm.client import LlmProvider, PromptVersion
from app.llm.errors import InvalidLlmOutputError
from app.llm.stage_call import StageAnswer
from app.llm.survey.stage import survey_output_from_text
from app.llm.survey.stored_results import (
    survey_answer_from_record,
    survey_cache_key,
    survey_record_from_answer,
)
from tests.sample_surveys import (
    SAMPLE_SURVEY_JSON,
    SURVEYED_AT,
    sample_survey_key,
    sample_survey_record,
    sample_survey_settings,
)


def test_cache_key_holds_image_settings_provider_prompt_and_schema() -> None:
    cache_key = survey_cache_key(
        image_hash=ContentHash(sha256_hex="c" * 64),
        settings=sample_survey_settings(),
        provider=LlmProvider.OPENAI,
    )

    assert cache_key == sample_survey_key()


def test_cache_key_names_the_temperature_sent() -> None:
    cache_key = survey_cache_key(
        image_hash=ContentHash(sha256_hex="c" * 64),
        settings=replace(sample_survey_settings(), temperature=0.5),
        provider=LlmProvider.OPENAI,
    )

    assert cache_key.temperature == 0.5


def test_answer_survives_the_trip_through_a_record() -> None:
    answer = StageAnswer(
        output=survey_output_from_text(SAMPLE_SURVEY_JSON),
        provenance=LlmCallProvenance(
            provider=LlmProvider.OPENAI,
            model="gpt-test",
            prompt_version=PromptVersion("survey/v1"),
            timestamp=SURVEYED_AT,
            input_tokens=1200,
            output_tokens=340,
            call_duration_seconds=4.5,
        ),
    )

    record = survey_record_from_answer(cache_key=sample_survey_key(), answer=answer)

    assert survey_answer_from_record(record=record) == answer


def test_stored_output_that_breaks_the_schema_is_rejected() -> None:
    record = replace(sample_survey_record(), output_json='{"staves": 3}')

    with pytest.raises(InvalidLlmOutputError):
        survey_answer_from_record(record=record)

"""Survey answers, keys, records and settings for tests of storage, the stage and the service."""

import json
from datetime import UTC, datetime

from app.domain.jobs.content_hash import (
    ContentHash,
)
from app.domain.jobs.stored_surveys import (
    SurveyCacheKey,
    SurveyRecord,
)
from app.llm.calls.client import (
    LlmResponse,
    ReasoningEffort,
)
from app.llm.calls.stage_call import (
    RetryLimits,
)
from app.llm.survey.settings import (
    SurveySettings,
)
from tests.support.scripted_llm_client import SCRIPTED_USAGE
from tests.unit.llm.survey.sample_outputs import (
    sample_survey_output,
    sample_survey_staff,
    sample_voice_performer,
)

SURVEYED_AT = datetime(2026, 12, 21, 21, 30, tzinfo=UTC)


def sample_survey_json(*, voice_type: str) -> str:
    """A valid answer: one staff, sung by one voice."""
    staff = sample_survey_staff(
        staff_number=1, performers=[sample_voice_performer(voice_type=voice_type)]
    )
    return json.dumps(sample_survey_output(staves=[staff]))


SAMPLE_SURVEY_JSON = sample_survey_json(voice_type="soprano")


def sample_survey_settings(*, max_attempts: int = 3) -> SurveySettings:
    return SurveySettings(
        model="gpt-test",
        temperature=None,
        reasoning_effort=ReasoningEffort.LOW,
        max_output_tokens=4000,
        timeout_seconds=60,
        retry_limits=RetryLimits(max_attempts=max_attempts, base_delay_seconds=0),
    )


def sample_survey_key() -> SurveyCacheKey:
    return SurveyCacheKey(
        image_hash=ContentHash(sha256_hex="c" * 64),
        provider="openai",
        model="gpt-test",
        temperature=None,
        prompt_version="survey/v1",
        schema_version=1,
        reasoning_effort="low",
    )


def sample_survey_record() -> SurveyRecord:
    return SurveyRecord(
        cache_key=sample_survey_key(),
        output_json=SAMPLE_SURVEY_JSON,
        called_at=SURVEYED_AT,
        input_tokens=1200,
        output_tokens=340,
        call_duration_seconds=4.5,
    )


def survey_response(*, voice_type: str = "soprano") -> LlmResponse:
    return LlmResponse(output_text=sample_survey_json(voice_type=voice_type), usage=SCRIPTED_USAGE)

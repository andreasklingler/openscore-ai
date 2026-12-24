from uuid import UUID

import pytest

from app.domain.jobs.job import (
    JobId,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.llm.calls.client import (
    ImageMediaType,
    LlmResponse,
    ReasoningEffort,
)
from app.llm.calls.errors import (
    InvalidLlmOutputError,
)
from app.llm.calls.prompt_files import (
    load_prompt_instructions,
)
from app.llm.calls.sheet_budget import (
    InMemorySheetBudget,
)
from app.llm.survey.output_schema import (
    SURVEY_SCHEMA_NAME,
    sheet_survey_json_schema,
)
from app.llm.survey.stage import (
    SURVEY_PROMPT_VERSION,
    PageSurveyRequest,
    run_survey_stage,
)
from tests.support.sample_surveys import sample_survey_settings, survey_response
from tests.support.scripted_llm_client import SCRIPTED_USAGE, ScriptedLlmClient

pytestmark = pytest.mark.anyio

PAGE_IMAGE_PNG = b"page image png"


def survey_request(*, page_number: int = 1, max_attempts: int = 3) -> PageSurveyRequest:
    return PageSurveyRequest(
        job_id=JobId(UUID("12345678-1234-5678-1234-567812345678")),
        page_number=page_number,
        page_image_png=PAGE_IMAGE_PNG,
        settings=sample_survey_settings(max_attempts=max_attempts),
        budget=InMemorySheetBudget(token_limit=100_000, tokens_already_used=0),
    )


async def test_request_carries_prompt_schema_image_and_settings() -> None:
    client = ScriptedLlmClient(outcomes=[survey_response()], answers_surveys_apart=False)

    await run_survey_stage(request=survey_request(), client=client)

    sent_request = client.requests[0]
    assert sent_request.model == "gpt-test"
    assert sent_request.temperature is None
    assert sent_request.reasoning_effort is ReasoningEffort.LOW
    assert sent_request.max_output_tokens == 4000
    assert sent_request.timeout_seconds == 60
    assert sent_request.prompt_version == "survey/v4"
    assert sent_request.instructions == load_prompt_instructions(
        prompt_version=SURVEY_PROMPT_VERSION
    )
    assert sent_request.page_image.media_type is ImageMediaType.PNG
    assert sent_request.page_image.data == PAGE_IMAGE_PNG
    assert sent_request.output_schema_name == SURVEY_SCHEMA_NAME
    assert sent_request.output_json_schema == sheet_survey_json_schema()


async def test_valid_answer_is_returned() -> None:
    client = ScriptedLlmClient(outcomes=[survey_response()], answers_surveys_apart=False)

    answer = await run_survey_stage(request=survey_request(), client=client)

    assert [staff.staff_number for staff in answer.output.staves] == [1]


async def test_answer_that_breaks_the_survey_schema_is_retried() -> None:
    invalid_response = LlmResponse(output_text='{"staves": []}', usage=SCRIPTED_USAGE)
    client = ScriptedLlmClient(
        outcomes=[invalid_response, survey_response()], answers_surveys_apart=False
    )

    await run_survey_stage(request=survey_request(), client=client)

    assert len(client.requests) == 2


async def test_attempts_are_limited_by_the_survey_settings() -> None:
    invalid_response = LlmResponse(output_text='{"staves": []}', usage=SCRIPTED_USAGE)
    client = ScriptedLlmClient(
        outcomes=[invalid_response, survey_response()], answers_surveys_apart=False
    )

    with pytest.raises(InvalidLlmOutputError):
        await run_survey_stage(request=survey_request(max_attempts=1), client=client)


def test_request_repr_leaves_out_the_page_image() -> None:
    assert "page image png" not in repr(survey_request())


def test_page_number_zero_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="page_number"):
        survey_request(page_number=0)

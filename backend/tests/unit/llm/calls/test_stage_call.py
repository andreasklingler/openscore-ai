import logging
from datetime import UTC
from uuid import UUID

import pytest
from pydantic import BaseModel

from app.domain.jobs.job import (
    JobId,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.llm.calls.client import (
    ImageMediaType,
    LlmImage,
    LlmProvider,
    LlmRequest,
    LlmResponse,
    PromptVersion,
)
from app.llm.calls.errors import (
    InvalidLlmOutputError,
    LlmCallError,
    LlmOutputTruncatedError,
    LlmRefusalError,
    LlmRequestRejectedError,
    SheetBudgetExceededError,
    TransientLlmError,
)
from app.llm.calls.sheet_budget import (
    InMemorySheetBudget,
)
from app.llm.calls.stage_call import (
    RetryLimits,
    StageCall,
    StageCallLogContext,
    run_stage_call,
    validated_output_from_text,
)
from tests.support.scripted_llm_client import (
    SCRIPTED_TOKENS_PER_CALL,
    SCRIPTED_USAGE,
    ScriptedLlmClient,
)

pytestmark = pytest.mark.anyio

JOB_ID = JobId(UUID("12345678-1234-5678-1234-567812345678"))
SHEET_CONTENT = "secret title"
LLM_REQUEST = LlmRequest(
    model="gpt-test",
    temperature=None,
    prompt_version=PromptVersion("survey/v1"),
    instructions="Say how many staves there are.",
    page_image=LlmImage(media_type=ImageMediaType.PNG, data=b"page image png"),
    output_schema_name="staff_count",
    output_json_schema={},
    max_output_tokens=100,
    timeout_seconds=10,
)


class StaffCountOutput(BaseModel):
    staff_count: int


def staff_count_from_text(output_text: str) -> StaffCountOutput:
    return validated_output_from_text(output_text=output_text, output_model=StaffCountOutput)


def valid_response() -> LlmResponse:
    return LlmResponse(output_text='{"staff_count": 4}', usage=SCRIPTED_USAGE)


def invalid_response() -> LlmResponse:
    return LlmResponse(output_text=f'{{"staff_count": "{SHEET_CONTENT}"}}', usage=SCRIPTED_USAGE)


def transient_error() -> TransientLlmError:
    return TransientLlmError(message="Timed out.", usage=SCRIPTED_USAGE)


def roomy_budget() -> InMemorySheetBudget:
    return InMemorySheetBudget(token_limit=100_000, tokens_already_used=0)


def stage_call(
    *, budget: InMemorySheetBudget | None = None, retry_limits: RetryLimits | None = None
) -> StageCall[StaffCountOutput]:
    return StageCall(
        llm_request=LLM_REQUEST,
        read_output=staff_count_from_text,
        retry_limits=retry_limits or RetryLimits(max_attempts=3, base_delay_seconds=0),
        budget=budget or roomy_budget(),
        log_context=StageCallLogContext(stage_name="count", job_id=JOB_ID, page_number=2),
    )


async def test_valid_answer_is_returned_with_its_provenance() -> None:
    client = ScriptedLlmClient(outcomes=[valid_response()])

    answer = await run_stage_call(stage_call=stage_call(), client=client)

    assert answer.output == StaffCountOutput(staff_count=4)
    assert answer.provenance.provider is LlmProvider.OPENAI
    assert answer.provenance.model == "gpt-test"
    assert answer.provenance.prompt_version == "survey/v1"
    assert answer.provenance.input_tokens == SCRIPTED_USAGE.input_tokens
    assert answer.provenance.output_tokens == SCRIPTED_USAGE.output_tokens
    assert answer.provenance.timestamp.tzinfo is UTC


async def test_provenance_records_how_long_the_successful_call_took(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The clock is read once before and once after the call.
    clock_readings = iter([100.0, 112.5])
    monkeypatch.setattr("app.llm.calls.stage_call.perf_counter", lambda: next(clock_readings))
    client = ScriptedLlmClient(outcomes=[valid_response()])

    answer = await run_stage_call(stage_call=stage_call(), client=client)

    assert answer.provenance.call_duration_seconds == 12.5


async def test_transient_errors_and_invalid_output_are_retried_and_every_token_counts() -> None:
    client = ScriptedLlmClient(outcomes=[transient_error(), invalid_response(), valid_response()])
    budget = roomy_budget()

    answer = await run_stage_call(stage_call=stage_call(budget=budget), client=client)

    assert answer.output.staff_count == 4
    assert client.requests == [LLM_REQUEST] * 3
    assert budget.tokens_used == 3 * SCRIPTED_TOKENS_PER_CALL


@pytest.mark.parametrize(
    ("last_outcome", "error_type"),
    [(transient_error(), TransientLlmError), (invalid_response(), InvalidLlmOutputError)],
)
async def test_failure_of_the_last_attempt_is_raised(
    last_outcome: LlmResponse | LlmCallError, error_type: type[Exception]
) -> None:
    client = ScriptedLlmClient(outcomes=[transient_error(), last_outcome, valid_response()])
    retry_limits = RetryLimits(max_attempts=2, base_delay_seconds=0)

    with pytest.raises(error_type):
        await run_stage_call(stage_call=stage_call(retry_limits=retry_limits), client=client)

    assert len(client.requests) == 2


@pytest.mark.parametrize(
    "error",
    [
        LlmRefusalError(message="Refused.", usage=SCRIPTED_USAGE),
        LlmRequestRejectedError(message="Rejected.", usage=SCRIPTED_USAGE),
        LlmOutputTruncatedError(message="Cut off.", usage=SCRIPTED_USAGE),
    ],
)
async def test_errors_that_would_repeat_are_not_retried_but_their_tokens_count(
    error: LlmCallError,
) -> None:
    client = ScriptedLlmClient(outcomes=[error, valid_response()])
    budget = roomy_budget()

    with pytest.raises(type(error)):
        await run_stage_call(stage_call=stage_call(budget=budget), client=client)

    assert len(client.requests) == 1
    assert budget.tokens_used == SCRIPTED_TOKENS_PER_CALL


async def test_used_up_budget_stops_before_the_first_attempt() -> None:
    client = ScriptedLlmClient(outcomes=[valid_response()])
    budget = InMemorySheetBudget(token_limit=1000, tokens_already_used=1000)

    with pytest.raises(SheetBudgetExceededError):
        await run_stage_call(stage_call=stage_call(budget=budget), client=client)

    assert client.requests == []


async def test_budget_used_up_by_a_failed_attempt_stops_the_retry() -> None:
    client = ScriptedLlmClient(outcomes=[transient_error(), valid_response()])
    budget = InMemorySheetBudget(token_limit=SCRIPTED_TOKENS_PER_CALL, tokens_already_used=0)

    with pytest.raises(SheetBudgetExceededError):
        await run_stage_call(stage_call=stage_call(budget=budget), client=client)

    assert len(client.requests) == 1


async def test_waits_double_between_attempts(monkeypatch: pytest.MonkeyPatch) -> None:
    waited_seconds: list[float] = []

    async def record_wait(delay_seconds: float) -> None:
        waited_seconds.append(delay_seconds)

    monkeypatch.setattr("app.llm.calls.stage_call.sleep", record_wait)
    client = ScriptedLlmClient(outcomes=[transient_error()] * 3 + [valid_response()])
    retry_limits = RetryLimits(max_attempts=4, base_delay_seconds=2)

    await run_stage_call(stage_call=stage_call(retry_limits=retry_limits), client=client)

    assert waited_seconds == [2, 4, 8]


async def test_attempts_are_logged_with_stage_job_page_and_outcome(
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = ScriptedLlmClient(outcomes=[transient_error(), invalid_response(), valid_response()])

    with caplog.at_level(logging.INFO, logger="app.llm.calls.stage_call"):
        await run_stage_call(stage_call=stage_call(), client=client)

    attempt = f"Stage attempt finished stage=count job_id={JOB_ID} page_number=2 attempt="
    assert f"{attempt}1 outcome=TransientLlmError" in caplog.messages
    assert f"{attempt}2 outcome=invalid_output" in caplog.messages
    assert f"{attempt}3 outcome=success" in caplog.messages
    assert (
        f"Stage attempt started stage=count job_id={JOB_ID} page_number=2 attempt=1 max_attempts=3"
    ) in caplog.messages


def test_invalid_values_never_reach_the_log_or_the_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with (
        caplog.at_level(logging.DEBUG),
        pytest.raises(InvalidLlmOutputError) as raised,
    ):
        staff_count_from_text(invalid_response().output_text)

    assert "staff_count: int_parsing" in caplog.text
    assert SHEET_CONTENT not in caplog.text
    assert SHEET_CONTENT not in str(raised.value)
    assert raised.value.__cause__ is None
    assert raised.value.__suppress_context__ is True


def test_text_that_is_not_json_is_invalid_output() -> None:
    with pytest.raises(InvalidLlmOutputError):
        staff_count_from_text("not json")


async def test_answer_repr_leaves_out_the_output() -> None:
    client = ScriptedLlmClient(outcomes=[valid_response()])

    answer = await run_stage_call(stage_call=stage_call(), client=client)

    assert "staff_count" not in repr(answer)


def test_retry_limits_reject_zero_attempts() -> None:
    with pytest.raises(InvalidDomainValueError, match="max_attempts"):
        RetryLimits(max_attempts=0, base_delay_seconds=0)

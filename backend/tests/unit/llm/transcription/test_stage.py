import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC
from uuid import UUID

import pytest

from app.domain.jobs.job import JobId
from app.llm.client import (
    ImageMediaType,
    LlmProvider,
    LlmRequest,
    LlmResponse,
    LlmTokenUsage,
    PromptVersion,
    ReasoningEffort,
)
from app.llm.errors import (
    InvalidLlmOutputError,
    LlmCallError,
    LlmOutputTruncatedError,
    LlmRefusalError,
    SheetBudgetExceededError,
    TransientLlmError,
)
from app.llm.sheet_budget import InMemorySheetBudget
from app.llm.transcription.page_conversion import UnconvertibleAiOutputError
from app.llm.transcription.settings import TranscriptionSettings
from app.llm.transcription.stage import (
    PageTranscriptionRequest,
    run_transcription_stage,
)
from app.llm.transcription.voiced_output_schema import (
    VOICED_SCHEMA_NAME,
    VOICED_SCHEMA_VERSION,
    voiced_page_json_schema,
)
from tests.unit.llm.transcription.sample_marked_outputs import sample_marked_staff_page_output
from tests.unit.llm.transcription.sample_voiced_outputs import sample_one_note_voiced_page

pytestmark = pytest.mark.anyio

JOB_ID = JobId(UUID("12345678-1234-5678-1234-567812345678"))
PAGE_IMAGE_PNG = b"page image png"
VALID_OUTPUT_TEXT = json.dumps(sample_one_note_voiced_page())
SHEET_CONTENT_PITCH = "Gb7"
INVALID_OUTPUT_TEXT = json.dumps({"staves": [{"pitch": SHEET_CONTENT_PITCH}]})
USAGE = LlmTokenUsage(input_tokens=100, output_tokens=50)

type ScriptedOutcome = LlmResponse | LlmCallError


@dataclass(kw_only=True)
class ScriptedLlmClient:
    """Answers each attempt with the next scripted response or error."""

    outcomes: Sequence[ScriptedOutcome]
    requests: list[LlmRequest] = field(default_factory=list[LlmRequest])

    @property
    def provider(self) -> LlmProvider:
        return LlmProvider.OPENAI

    async def complete(self, *, request: LlmRequest) -> LlmResponse:
        outcome = self.outcomes[len(self.requests)]
        self.requests.append(request)
        if isinstance(outcome, LlmCallError):
            raise outcome
        return outcome


def valid_response() -> LlmResponse:
    return LlmResponse(output_text=VALID_OUTPUT_TEXT, usage=USAGE)


def invalid_response() -> LlmResponse:
    return LlmResponse(output_text=INVALID_OUTPUT_TEXT, usage=USAGE)


def transient_error() -> TransientLlmError:
    return TransientLlmError(message="Timed out.", usage=USAGE)


def stage_settings(*, max_attempts: int = 3) -> TranscriptionSettings:
    return TranscriptionSettings(
        model="gpt-test",
        temperature=0,
        max_output_tokens=4000,
        timeout_seconds=60,
        max_attempts=max_attempts,
        retry_base_delay_seconds=0,
    )


def page_request(
    *, budget: InMemorySheetBudget, settings: TranscriptionSettings
) -> PageTranscriptionRequest:
    return PageTranscriptionRequest(
        job_id=JOB_ID,
        page_number=2,
        page_image_png=PAGE_IMAGE_PNG,
        settings=settings,
        budget=budget,
        page_layout=None,
    )


def roomy_budget() -> InMemorySheetBudget:
    return InMemorySheetBudget(token_limit=100_000, tokens_already_used=0)


async def test_valid_output_is_returned_with_schema_version() -> None:
    client = ScriptedLlmClient(outcomes=[valid_response()])
    request = page_request(budget=roomy_budget(), settings=stage_settings())

    stored = await run_transcription_stage(request=request, client=client)

    assert len(stored.output.staves[0].measures) == 1
    assert stored.schema_version == VOICED_SCHEMA_VERSION


async def test_provenance_records_provider_model_prompt_and_tokens() -> None:
    client = ScriptedLlmClient(outcomes=[valid_response()])
    request = page_request(budget=roomy_budget(), settings=stage_settings())

    stored = await run_transcription_stage(request=request, client=client)

    provenance = stored.provenance
    assert provenance.provider is LlmProvider.OPENAI
    assert provenance.model == "gpt-test"
    assert provenance.prompt_version == PromptVersion("transcription/v4")
    assert provenance.input_tokens == 100
    assert provenance.output_tokens == 50
    assert provenance.timestamp.tzinfo is UTC


async def test_request_carries_prompt_schema_image_and_settings() -> None:
    client = ScriptedLlmClient(outcomes=[valid_response()])
    request = page_request(budget=roomy_budget(), settings=stage_settings())

    await run_transcription_stage(request=request, client=client)

    sent_request = client.requests[0]
    assert sent_request.model == "gpt-test"
    assert sent_request.temperature == 0
    assert sent_request.max_output_tokens == 4000
    assert sent_request.timeout_seconds == 60
    assert sent_request.page_image.media_type is ImageMediaType.PNG
    assert sent_request.page_image.data == PAGE_IMAGE_PNG
    assert sent_request.output_schema_name == VOICED_SCHEMA_NAME
    assert sent_request.output_json_schema == voiced_page_json_schema()
    assert "handwritten sheet music" in sent_request.instructions


async def test_request_carries_the_reasoning_effort() -> None:
    client = ScriptedLlmClient(outcomes=[valid_response()])
    settings = replace(stage_settings(), reasoning_effort=ReasoningEffort.LOW)
    request = page_request(budget=roomy_budget(), settings=settings)

    await run_transcription_stage(request=request, client=client)

    assert client.requests[0].reasoning_effort is ReasoningEffort.LOW


async def test_transient_error_is_retried() -> None:
    client = ScriptedLlmClient(outcomes=[transient_error(), valid_response()])
    request = page_request(budget=roomy_budget(), settings=stage_settings())

    stored = await run_transcription_stage(request=request, client=client)

    assert len(client.requests) == 2
    assert len(stored.output.staves[0].measures) == 1


async def test_invalid_output_is_retried() -> None:
    client = ScriptedLlmClient(outcomes=[invalid_response(), valid_response()])
    request = page_request(budget=roomy_budget(), settings=stage_settings())

    stored = await run_transcription_stage(request=request, client=client)

    assert len(client.requests) == 2
    assert len(stored.output.staves[0].measures) == 1


async def test_transient_error_on_the_last_attempt_is_raised() -> None:
    client = ScriptedLlmClient(outcomes=[transient_error(), transient_error()])
    request = page_request(budget=roomy_budget(), settings=stage_settings(max_attempts=2))

    with pytest.raises(TransientLlmError):
        await run_transcription_stage(request=request, client=client)

    assert len(client.requests) == 2


async def test_invalid_output_on_the_last_attempt_raises_invalid_output_error() -> None:
    client = ScriptedLlmClient(outcomes=[invalid_response(), invalid_response()])
    request = page_request(budget=roomy_budget(), settings=stage_settings(max_attempts=2))

    with pytest.raises(InvalidLlmOutputError):
        await run_transcription_stage(request=request, client=client)


async def test_output_that_is_not_json_is_invalid() -> None:
    client = ScriptedLlmClient(outcomes=[LlmResponse(output_text="not json", usage=USAGE)])
    request = page_request(budget=roomy_budget(), settings=stage_settings(max_attempts=1))

    with pytest.raises(InvalidLlmOutputError):
        await run_transcription_stage(request=request, client=client)


async def test_refusal_is_raised_without_retry() -> None:
    refusal = LlmRefusalError(message="Refused.", usage=USAGE)
    client = ScriptedLlmClient(outcomes=[refusal, valid_response()])
    request = page_request(budget=roomy_budget(), settings=stage_settings())

    with pytest.raises(LlmRefusalError):
        await run_transcription_stage(request=request, client=client)

    assert len(client.requests) == 1


async def test_truncated_output_is_raised_without_retry() -> None:
    truncated = LlmOutputTruncatedError(message="Cut off.", usage=USAGE)
    client = ScriptedLlmClient(outcomes=[truncated, valid_response()])
    request = page_request(budget=roomy_budget(), settings=stage_settings())

    with pytest.raises(LlmOutputTruncatedError):
        await run_transcription_stage(request=request, client=client)

    assert len(client.requests) == 1


async def test_used_up_budget_stops_before_the_first_attempt() -> None:
    client = ScriptedLlmClient(outcomes=[valid_response()])
    budget = InMemorySheetBudget(token_limit=1000, tokens_already_used=1000)
    request = page_request(budget=budget, settings=stage_settings())

    with pytest.raises(SheetBudgetExceededError):
        await run_transcription_stage(request=request, client=client)

    assert client.requests == []


async def test_budget_used_up_by_a_failed_attempt_stops_the_retry() -> None:
    client = ScriptedLlmClient(outcomes=[transient_error(), valid_response()])
    budget = InMemorySheetBudget(token_limit=150, tokens_already_used=0)
    request = page_request(budget=budget, settings=stage_settings())

    with pytest.raises(SheetBudgetExceededError):
        await run_transcription_stage(request=request, client=client)

    assert len(client.requests) == 1


async def test_tokens_of_every_attempt_are_recorded() -> None:
    client = ScriptedLlmClient(outcomes=[transient_error(), invalid_response(), valid_response()])
    budget = roomy_budget()
    request = page_request(budget=budget, settings=stage_settings())

    await run_transcription_stage(request=request, client=client)

    assert budget.tokens_used == 450


async def test_tokens_of_a_refused_attempt_are_recorded() -> None:
    refusal = LlmRefusalError(message="Refused.", usage=USAGE)
    client = ScriptedLlmClient(outcomes=[refusal])
    budget = roomy_budget()
    request = page_request(budget=budget, settings=stage_settings())

    with pytest.raises(LlmRefusalError):
        await run_transcription_stage(request=request, client=client)

    assert budget.tokens_used == 150


async def test_attempts_are_logged_with_job_and_page(caplog: pytest.LogCaptureFixture) -> None:
    client = ScriptedLlmClient(outcomes=[transient_error(), valid_response()])
    request = page_request(budget=roomy_budget(), settings=stage_settings())

    with caplog.at_level(logging.INFO, logger="app.llm.stage_call"):
        await run_transcription_stage(request=request, client=client)

    assert (
        f"Stage attempt finished stage=transcription job_id={JOB_ID} page_number=2 attempt=1 "
        "outcome=TransientLlmError"
    ) in caplog.messages
    assert (
        f"Stage attempt finished stage=transcription job_id={JOB_ID} page_number=2 attempt=2 "
        "outcome=success"
    ) in caplog.messages


async def test_invalid_output_values_never_reach_the_log_or_the_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = ScriptedLlmClient(outcomes=[invalid_response()])
    request = page_request(budget=roomy_budget(), settings=stage_settings(max_attempts=1))

    with (
        caplog.at_level(logging.DEBUG),
        pytest.raises(InvalidLlmOutputError) as raised,
    ):
        await run_transcription_stage(request=request, client=client)

    assert SHEET_CONTENT_PITCH not in caplog.text
    assert SHEET_CONTENT_PITCH not in str(raised.value)
    assert raised.value.__cause__ is None
    assert raised.value.__suppress_context__ is True


async def test_stage_waits_with_doubling_delays_between_attempts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    waited_seconds: list[float] = []

    async def record_wait(delay_seconds: float) -> None:
        waited_seconds.append(delay_seconds)

    monkeypatch.setattr("app.llm.stage_call.sleep", record_wait)
    client = ScriptedLlmClient(outcomes=[transient_error(), transient_error(), valid_response()])
    settings = replace(stage_settings(), retry_base_delay_seconds=2)
    request = page_request(budget=roomy_budget(), settings=settings)

    await run_transcription_stage(request=request, client=client)

    assert waited_seconds == [2.0, 4.0]


def test_request_repr_leaves_out_the_page_image() -> None:
    request = page_request(budget=roomy_budget(), settings=stage_settings())

    assert "page image png" not in repr(request)


def test_page_request_rejects_page_number_zero() -> None:
    with pytest.raises(ValueError, match="page_number"):
        PageTranscriptionRequest(
            job_id=JOB_ID,
            page_number=0,
            page_image_png=PAGE_IMAGE_PNG,
            settings=stage_settings(),
            budget=roomy_budget(),
            page_layout=None,
        )


class ScoreModelRejectsFirstOutput:
    """Stands in for the conversion check: the score model rejects only the first output."""

    def __init__(self) -> None:
        self.check_count = 0

    def __call__(self, output: object) -> None:
        del output  # what is checked does not matter here
        self.check_count += 1
        if self.check_count == 1:
            message = "the score model rejects the output (InvalidDomainValueError)"
            raise UnconvertibleAiOutputError(message)


async def test_output_the_score_model_rejects_is_retried_as_invalid_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.llm.transcription.stage.require_voiced_output_converts",
        ScoreModelRejectsFirstOutput(),
    )
    client = ScriptedLlmClient(outcomes=[valid_response(), valid_response()])
    request = page_request(budget=roomy_budget(), settings=stage_settings())

    stored = await run_transcription_stage(request=request, client=client)

    assert len(client.requests) == 2
    assert len(stored.output.staves[0].measures) == 1


async def test_output_the_score_model_rejects_on_the_last_attempt_is_invalid_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.llm.transcription.stage.require_voiced_output_converts",
        ScoreModelRejectsFirstOutput(),
    )
    client = ScriptedLlmClient(outcomes=[valid_response()])
    request = page_request(budget=roomy_budget(), settings=stage_settings(max_attempts=1))

    with pytest.raises(InvalidLlmOutputError, match="score model"):
        await run_transcription_stage(request=request, client=client)


async def test_provenance_records_how_long_the_successful_call_took(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The clock is read once before and once after the call.
    clock_readings = iter([100.0, 112.5])
    monkeypatch.setattr("app.llm.stage_call.perf_counter", lambda: next(clock_readings))
    client = ScriptedLlmClient(outcomes=[valid_response()])
    request = page_request(budget=roomy_budget(), settings=stage_settings())

    stored = await run_transcription_stage(request=request, client=client)

    assert stored.provenance.call_duration_seconds == 12.5


async def test_a_reading_with_marks_the_score_model_rejects_is_invalid_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.llm.transcription.stage.require_marked_output_converts",
        ScoreModelRejectsFirstOutput(),
    )
    answer = LlmResponse(
        output_text=json.dumps(sample_marked_staff_page_output(measures=[])), usage=USAGE
    )
    client = ScriptedLlmClient(outcomes=[answer])
    settings = replace(stage_settings(max_attempts=1), read_marks=True)
    request = page_request(budget=roomy_budget(), settings=settings)

    with pytest.raises(InvalidLlmOutputError, match="score model"):
        await run_transcription_stage(request=request, client=client)

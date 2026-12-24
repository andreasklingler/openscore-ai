import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC
from uuid import UUID

import pytest

from app.domain.jobs.job import JobId
from app.llm.calls.client import (
    ImageMediaType,
    LlmProvider,
    LlmRequest,
    LlmResponse,
    LlmTokenUsage,
    PromptVersion,
)
from app.llm.calls.errors import (
    InvalidLlmOutputError,
    LlmCallError,
    TransientLlmError,
)
from app.llm.calls.sheet_budget import InMemorySheetBudget
from app.llm.transcription.conversion.page_conversion import UnconvertibleAiOutputError
from app.llm.transcription.notes.settings import TranscriptionSettings
from app.llm.transcription.notes.stage import PageTranscriptionRequest, run_transcription_stage
from app.llm.transcription.schemas.voiced_output_schema import (
    VOICED_SCHEMA_NAME,
    VOICED_SCHEMA_VERSION,
    voiced_page_json_schema,
)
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


async def test_invalid_output_is_retried() -> None:
    client = ScriptedLlmClient(outcomes=[invalid_response(), valid_response()])
    request = page_request(budget=roomy_budget(), settings=stage_settings())

    stored = await run_transcription_stage(request=request, client=client)

    assert len(client.requests) == 2
    assert len(stored.output.staves[0].measures) == 1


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


def test_request_repr_leaves_out_the_page_image() -> None:
    request = page_request(budget=roomy_budget(), settings=stage_settings())

    assert "page image png" not in repr(request)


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
        "app.llm.transcription.notes.stage.require_voiced_output_converts",
        ScoreModelRejectsFirstOutput(),
    )
    client = ScriptedLlmClient(outcomes=[valid_response(), valid_response()])
    request = page_request(budget=roomy_budget(), settings=stage_settings())

    stored = await run_transcription_stage(request=request, client=client)

    assert len(client.requests) == 2
    assert len(stored.output.staves[0].measures) == 1

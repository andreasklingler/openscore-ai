"""The transcription stage: read one page image with the AI, with retries and a token budget.

See the transcription stage in docs/spec/modules/transcription.md and the flow on
docs/spec/stages/3-transcription.md. The stage builds the request from the versioned prompt,
owns the retry loop, asks the sheet budget before every attempt and validates the output.
Looking up and storing results is the transcription service's job.
"""

import logging
from asyncio import sleep
from dataclasses import dataclass, field
from datetime import UTC, datetime
from time import perf_counter

from pydantic import ValidationError

from app.domain.jobs import JobId
from app.domain.layout import PageLayout
from app.domain.score.provenance import FIRST_PAGE_NUMBER
from app.domain.validation import require_at_least
from app.llm.call_provenance import LlmCallProvenance
from app.llm.client import (
    ImageMediaType,
    LlmClient,
    LlmImage,
    LlmRequest,
    LlmResponse,
    PromptVersion,
)
from app.llm.errors import (
    InvalidLlmOutputError,
    LlmCallError,
    SheetBudgetExceededError,
    TransientLlmError,
)
from app.llm.prompt_files import load_prompt_instructions
from app.llm.transcription.multi_staff_output_schema import (
    MULTI_STAFF_SCHEMA_NAME,
    multi_staff_page_json_schema,
)
from app.llm.transcription.output_schema import (
    PAGE_TRANSCRIPTION_SCHEMA_NAME,
    PAGE_TRANSCRIPTION_SCHEMA_VERSION,
    PageTranscriptionOutput,
    page_transcription_json_schema,
)
from app.llm.transcription.page_conversion import (
    UnconvertibleAiOutputError,
    require_ai_output_converts,
)
from app.llm.transcription.page_layout_hint import layout_hint_from_page_layout
from app.llm.transcription.settings import TranscriptionSettings
from app.llm.transcription.sheet_budget import SheetBudget

logger = logging.getLogger(__name__)

TRANSCRIPTION_PROMPT_VERSION = PromptVersion("transcription/v2")
MULTI_STAFF_PROMPT_VERSION = PromptVersion("transcription/v3")
"""The prompt for several staves per system, with output schema version 3. Not live until the
pipeline switches to parts."""

FIRST_ATTEMPT_NUMBER = 1
SUCCESS_OUTCOME = "success"
INVALID_OUTPUT_OUTCOME = "invalid_output"


@dataclass(frozen=True, slots=True, kw_only=True)
class PageTranscriptionRequest:
    """Everything the stage needs to read one page.

    Attributes:
        job_id: The job the page belongs to; logged around each attempt.
        page_number: The page in the uploaded PDF, counted from 1; logged around each attempt.
        page_image_png: The rendered page as PNG. Left out of `repr`, so it never ends up in
            a log.
        settings: Model, parameters and limits.
        budget: The sheet's token budget, asked before and updated after every attempt.
        page_layout: The systems and staves image analysis found, or None to read the page
            without a layout hint. Only `multi_staff_llm_request_for_page` uses it; the live
            single-staff prompt takes no layout.
    """

    job_id: JobId
    page_number: int
    page_image_png: bytes = field(repr=False)
    settings: TranscriptionSettings
    budget: SheetBudget
    page_layout: PageLayout | None = None

    def __post_init__(self) -> None:
        """Check that the page number is counted from 1."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredTranscription:
    """The validated AI output for one page, as it is stored.

    The AI output is stored rather than the converted page, so a fix in the conversion never
    needs a new paid call.

    Attributes:
        output: The validated AI output.
        schema_version: The version of the output schema the output follows.
        provenance: The call that produced the output.
    """

    output: PageTranscriptionOutput
    schema_version: int
    provenance: LlmCallProvenance


@dataclass(frozen=True, slots=True, kw_only=True)
class _Attempt:
    """One attempt at reading a page, with what is logged about it."""

    page_request: PageTranscriptionRequest
    llm_request: LlmRequest
    attempt_number: int


@dataclass(frozen=True, slots=True, kw_only=True)
class _TimedResponse:
    """A successful answer together with how long the call took."""

    response: LlmResponse
    call_duration_seconds: float


async def run_transcription_stage(
    *, request: PageTranscriptionRequest, client: LlmClient
) -> StoredTranscription:
    """Read one page, retrying timeouts, server errors and invalid output.

    Steps, repeated up to `max_attempts` times:
        1. Stop if the sheet budget has no tokens left.
        2. Call the model once and record the tokens used, also when the call fails.
        3. Validate the output and return it with its provenance.
        4. On a retryable failure, wait (doubling the wait each time) and try again.

    Refusals, rejected requests and truncated output are not retried: a rejected request or
    the same token limit fails the same way again, and a refusal rarely changes, while every
    retry costs tokens.

    Raises:
        SheetBudgetExceededError: The budget had no tokens left before an attempt.
        TransientLlmError: The last attempt timed out or hit a server error.
        InvalidLlmOutputError: The last attempt's output did not match the schema.
        LlmCallError: Any other failed call, for example a refusal, raised at once.
    """
    llm_request = llm_request_for_page(page_request=request)
    max_attempts = request.settings.max_attempts
    attempt_number = FIRST_ATTEMPT_NUMBER
    while True:
        _require_tokens_left(page_request=request)
        attempt = _Attempt(
            page_request=request, llm_request=llm_request, attempt_number=attempt_number
        )
        try:
            return await _run_attempt(attempt=attempt, client=client)
        except (TransientLlmError, InvalidLlmOutputError):
            if attempt_number >= max_attempts:
                raise
        # Only a retryable failure with attempts left gets here: wait, then try again.
        delay_seconds = retry_delay_seconds(
            retry_number=attempt_number,
            base_delay_seconds=request.settings.retry_base_delay_seconds,
        )
        await sleep(delay_seconds)
        attempt_number += 1


def llm_request_for_page(*, page_request: PageTranscriptionRequest) -> LlmRequest:
    """Build the provider request from the prompt, the output schema and the settings."""
    settings = page_request.settings
    return LlmRequest(
        model=settings.model,
        temperature=settings.temperature,
        reasoning_effort=settings.reasoning_effort,
        prompt_version=TRANSCRIPTION_PROMPT_VERSION,
        instructions=load_prompt_instructions(prompt_version=TRANSCRIPTION_PROMPT_VERSION),
        page_image=LlmImage(media_type=ImageMediaType.PNG, data=page_request.page_image_png),
        output_schema_name=PAGE_TRANSCRIPTION_SCHEMA_NAME,
        output_json_schema=page_transcription_json_schema(),
        max_output_tokens=settings.max_output_tokens,
        timeout_seconds=settings.timeout_seconds,
    )


def multi_staff_llm_request_for_page(*, page_request: PageTranscriptionRequest) -> LlmRequest:
    """Build the request for a page of several staves per system, with its layout if known.

    Built beside `llm_request_for_page`, which stays live until the pipeline switches to parts.
    """
    settings = page_request.settings
    return LlmRequest(
        model=settings.model,
        temperature=settings.temperature,
        reasoning_effort=settings.reasoning_effort,
        prompt_version=MULTI_STAFF_PROMPT_VERSION,
        instructions=multi_staff_instructions(page_layout=page_request.page_layout),
        page_image=LlmImage(media_type=ImageMediaType.PNG, data=page_request.page_image_png),
        output_schema_name=MULTI_STAFF_SCHEMA_NAME,
        output_json_schema=multi_staff_page_json_schema(),
        max_output_tokens=settings.max_output_tokens,
        timeout_seconds=settings.timeout_seconds,
    )


def multi_staff_instructions(*, page_layout: PageLayout | None) -> str:
    """Return the multi-staff prompt, followed by the layout hint when there is a usable layout."""
    prompt = load_prompt_instructions(prompt_version=MULTI_STAFF_PROMPT_VERSION)
    layout_hint = layout_hint_from_page_layout(page_layout=page_layout)
    if layout_hint is None:
        return prompt
    return f"{prompt}\n{layout_hint}\n"


def retry_delay_seconds(*, retry_number: int, base_delay_seconds: float) -> float:
    """Return the wait before a retry: the base delay, doubled for each earlier retry.

    Args:
        retry_number: Which retry follows, counted from 1.
        base_delay_seconds: The wait before the first retry.
    """
    earlier_retries = retry_number - 1
    return base_delay_seconds * 2**earlier_retries


def page_output_from_text(*, output_text: str) -> PageTranscriptionOutput:
    """Validate the raw JSON output against the page schema and the score model.

    An output the score model rejects counts as invalid output too, so the stage retries it
    and never stores it.

    Raises:
        InvalidLlmOutputError: The text is not JSON, does not match the schema, or does not
            convert into a page of the score model.
    """
    try:
        output = PageTranscriptionOutput.model_validate_json(output_text)
    except ValidationError as error:
        _log_validation_problems(error=error)
        # `from None`: the chained ValidationError would print the invalid values, which are
        # sheet contents, into any traceback that gets logged. The locations are logged above.
        raise InvalidLlmOutputError(
            message=f"The AI output did not match the page schema ({error.error_count()} errors)."
        ) from None
    try:
        require_ai_output_converts(output)
    except UnconvertibleAiOutputError as error:
        logger.warning("AI output does not convert: %s", error)
        raise InvalidLlmOutputError(message="The AI output does not fit the score model.") from None
    return output


def _require_tokens_left(*, page_request: PageTranscriptionRequest) -> None:
    """Raise `SheetBudgetExceededError` if the sheet budget has no tokens left."""
    if page_request.budget.has_tokens_left():
        return
    logger.warning(
        "Sheet token budget used up job_id=%s page_number=%d",
        page_request.job_id,
        page_request.page_number,
    )
    raise SheetBudgetExceededError(message="The sheet used up its token budget.")


async def _run_attempt(*, attempt: _Attempt, client: LlmClient) -> StoredTranscription:
    """Call the model once, record the tokens and validate the output."""
    _log_attempt_start(attempt=attempt)
    budget = attempt.page_request.budget
    call_started_at = perf_counter()
    try:
        response = await client.complete(request=attempt.llm_request)
    except LlmCallError as error:
        budget.record_usage(usage=error.usage)
        _log_attempt_outcome(attempt=attempt, outcome=type(error).__name__)
        raise
    call_duration_seconds = perf_counter() - call_started_at
    budget.record_usage(usage=response.usage)
    try:
        output = page_output_from_text(output_text=response.output_text)
    except InvalidLlmOutputError:
        _log_attempt_outcome(attempt=attempt, outcome=INVALID_OUTPUT_OUTCOME)
        raise
    _log_attempt_outcome(attempt=attempt, outcome=SUCCESS_OUTCOME)
    provenance = _provenance_of_response(
        llm_request=attempt.llm_request,
        timed_response=_TimedResponse(
            response=response, call_duration_seconds=call_duration_seconds
        ),
        client=client,
    )
    return StoredTranscription(
        output=output, schema_version=PAGE_TRANSCRIPTION_SCHEMA_VERSION, provenance=provenance
    )


def _provenance_of_response(
    *, llm_request: LlmRequest, timed_response: _TimedResponse, client: LlmClient
) -> LlmCallProvenance:
    """Record which provider, model and prompt answered, when, how fast and for how much."""
    usage = timed_response.response.usage
    return LlmCallProvenance(
        provider=client.provider,
        model=llm_request.model,
        prompt_version=llm_request.prompt_version,
        timestamp=datetime.now(tz=UTC),
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        call_duration_seconds=timed_response.call_duration_seconds,
    )


def _log_attempt_start(*, attempt: _Attempt) -> None:
    """Log job, page and attempt number. The client logs provider, model and tokens."""
    logger.info(
        "Transcription attempt started job_id=%s page_number=%d attempt=%d max_attempts=%d",
        attempt.page_request.job_id,
        attempt.page_request.page_number,
        attempt.attempt_number,
        attempt.page_request.settings.max_attempts,
    )


def _log_attempt_outcome(*, attempt: _Attempt, outcome: str) -> None:
    """Log how an attempt ended, never the output itself."""
    logger.info(
        "Transcription attempt finished job_id=%s page_number=%d attempt=%d outcome=%s",
        attempt.page_request.job_id,
        attempt.page_request.page_number,
        attempt.attempt_number,
        outcome,
    )


def _log_validation_problems(*, error: ValidationError) -> None:
    """Log where the output broke the schema and how, without the invalid values."""
    problems = error.errors(include_url=False, include_context=False, include_input=False)
    problem_texts = [
        f"{_location_text(location=problem['loc'])}: {problem['type']}" for problem in problems
    ]
    logger.warning("Invalid AI output problems=%s", problem_texts)


def _location_text(*, location: tuple[int | str, ...]) -> str:
    """Write a validation error location like `measures.0.events.2.pitch`."""
    location_parts = [str(part) for part in location]
    return ".".join(location_parts)

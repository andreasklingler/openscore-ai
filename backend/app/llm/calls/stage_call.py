"""One AI call of a stage: attempts, retries, token budget and output validation.

A stage builds the request and says how to read the answer; `run_stage_call` does the rest. See
the retry rules in docs/spec/modules/survey.md. Nothing here knows about music.
"""

import logging
from asyncio import sleep
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from time import perf_counter

from pydantic import BaseModel, ValidationError

from app.domain.jobs.job import (
    JobId,
)
from app.domain.shared.validation import (
    require_at_least,
)
from app.llm.calls.call_provenance import (
    LlmCallProvenance,
)
from app.llm.calls.client import (
    LlmClient,
    LlmRequest,
)
from app.llm.calls.errors import (
    InvalidLlmOutputError,
    LlmCallError,
    SheetBudgetExceededError,
    TransientLlmError,
)
from app.llm.calls.sheet_budget import (
    SheetBudget,
)

logger = logging.getLogger(__name__)

FIRST_ATTEMPT_NUMBER = 1
MINIMUM_ATTEMPTS = 1
SUCCESS_OUTCOME = "success"
INVALID_OUTPUT_OUTCOME = "invalid_output"


@dataclass(frozen=True, slots=True, kw_only=True)
class RetryLimits:
    """How often a call is tried, and how long to wait in between.

    Attributes:
        max_attempts: Attempts in total, the first one included.
        base_delay_seconds: The wait before the first retry; it doubles before each further
            retry.
    """

    max_attempts: int
    base_delay_seconds: float

    def __post_init__(self) -> None:
        """Require at least one attempt, so the model is always called once."""
        require_at_least(
            field_name="max_attempts", value=self.max_attempts, minimum=MINIMUM_ATTEMPTS
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class StageCallLogContext:
    """What is logged around each attempt, because the client doesn't know it.

    Attributes:
        stage_name: The stage that calls, for example `survey`.
        job_id: The job the page belongs to.
        page_number: The page in the uploaded PDF, counted from 1.
    """

    stage_name: str
    job_id: JobId
    page_number: int


@dataclass(frozen=True, slots=True, kw_only=True)
class StageCall[OutputT]:
    """One AI call of a stage.

    Attributes:
        llm_request: The request, sent unchanged on every attempt.
        read_output: Turns the answer's text into the validated output, or raises
            `InvalidLlmOutputError`.
        retry_limits: How often to try, and how long to wait in between.
        budget: The sheet's token budget, asked before and updated after every attempt.
        log_context: The stage, job and page named in the log.
    """

    llm_request: LlmRequest
    read_output: Callable[[str], OutputT]
    retry_limits: RetryLimits
    budget: SheetBudget
    log_context: StageCallLogContext


@dataclass(frozen=True, slots=True, kw_only=True)
class StageAnswer[OutputT]:
    """The validated answer to a stage's call, new or read back from storage.

    Attributes:
        output: The validated output. Left out of `repr`, because it holds sheet contents.
        provenance: The successful attempt that produced the output.
    """

    output: OutputT = field(repr=False)
    provenance: LlmCallProvenance


async def run_stage_call[OutputT](
    *, stage_call: StageCall[OutputT], client: LlmClient
) -> StageAnswer[OutputT]:
    """Call the model, retrying timeouts, server errors and invalid output.

    Steps, repeated up to `max_attempts` times:
        1. Stop if the sheet budget has no tokens left.
        2. Call the model once and record the tokens used, also when the call fails.
        3. Validate the output and return it with its provenance.
        4. On a retryable failure, wait (doubling the wait each time) and try again.

    Refusals, rejected requests and truncated output are not retried: they would most likely
    fail the same way again, while every retry costs tokens.

    Raises:
        SheetBudgetExceededError: The budget had no tokens left before an attempt.
        TransientLlmError: The last attempt timed out or hit a server error.
        InvalidLlmOutputError: The last attempt's output was invalid.
        LlmCallError: Any other failed call, for example a refusal, raised at once.
    """
    retry_limits = stage_call.retry_limits
    attempt_number = FIRST_ATTEMPT_NUMBER
    while True:
        _require_tokens_left(stage_call=stage_call)
        try:
            return await _run_attempt(
                stage_call=stage_call, attempt_number=attempt_number, client=client
            )
        except (TransientLlmError, InvalidLlmOutputError):
            if attempt_number >= retry_limits.max_attempts:
                raise
        # Only a retryable failure with attempts left gets here: wait, then try again.
        await sleep(_delay_before_retry(retry_number=attempt_number, retry_limits=retry_limits))
        attempt_number += 1


def validated_output_from_text[ModelT: BaseModel](
    *, output_text: str, output_model: type[ModelT]
) -> ModelT:
    """Validate the raw JSON answer against the stage's output schema.

    Raises:
        InvalidLlmOutputError: The text is not JSON or does not match the schema.
    """
    try:
        return output_model.model_validate_json(output_text)
    except ValidationError as error:
        _log_validation_problems(error=error)
        # `from None`: the chained ValidationError would print the invalid values, which are
        # sheet contents, into any traceback that gets logged. The locations are logged above.
        raise InvalidLlmOutputError(
            message=f"The AI output did not match the schema ({error.error_count()} errors)."
        ) from None


def _delay_before_retry(*, retry_number: int, retry_limits: RetryLimits) -> float:
    """Return the wait in seconds before a retry, counted from 1: the base delay, then doubled."""
    earlier_retries = retry_number - 1
    return retry_limits.base_delay_seconds * 2**earlier_retries


def _require_tokens_left[OutputT](*, stage_call: StageCall[OutputT]) -> None:
    """Raise `SheetBudgetExceededError` if the sheet budget has no tokens left."""
    if stage_call.budget.has_tokens_left():
        return
    log_context = stage_call.log_context
    logger.warning(
        "Sheet token budget used up stage=%s job_id=%s page_number=%d",
        log_context.stage_name,
        log_context.job_id,
        log_context.page_number,
    )
    raise SheetBudgetExceededError(message="The sheet used up its token budget.")


async def _run_attempt[OutputT](
    *, stage_call: StageCall[OutputT], attempt_number: int, client: LlmClient
) -> StageAnswer[OutputT]:
    """Call the model once, validate the answer and log the start and end of the attempt."""
    _log_attempt_start(stage_call=stage_call, attempt_number=attempt_number)
    try:
        answer = await _call_model_once(stage_call=stage_call, client=client)
    except (LlmCallError, InvalidLlmOutputError) as error:
        _log_failed_attempt(
            log_context=stage_call.log_context, attempt_number=attempt_number, error=error
        )
        raise
    _log_attempt_outcome(
        log_context=stage_call.log_context, attempt_number=attempt_number, outcome=SUCCESS_OUTCOME
    )
    return answer


async def _call_model_once[OutputT](
    *, stage_call: StageCall[OutputT], client: LlmClient
) -> StageAnswer[OutputT]:
    """Send the request once, record its tokens in the budget and validate the answer."""
    llm_request = stage_call.llm_request
    call_started_at = perf_counter()
    try:
        response = await client.complete(request=llm_request)
    except LlmCallError as error:
        stage_call.budget.record_usage(usage=error.usage)
        raise
    call_duration_seconds = perf_counter() - call_started_at
    answered_at = datetime.now(tz=UTC)
    stage_call.budget.record_usage(usage=response.usage)
    output = stage_call.read_output(response.output_text)
    provenance = LlmCallProvenance(
        provider=client.provider,
        model=llm_request.model,
        prompt_version=llm_request.prompt_version,
        timestamp=answered_at,
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
        call_duration_seconds=call_duration_seconds,
    )
    return StageAnswer(output=output, provenance=provenance)


def _log_attempt_start[OutputT](*, stage_call: StageCall[OutputT], attempt_number: int) -> None:
    """Log that an attempt starts, so a call that hangs can be seen."""
    log_context = stage_call.log_context
    logger.info(
        "Stage attempt started stage=%s job_id=%s page_number=%d attempt=%d max_attempts=%d",
        log_context.stage_name,
        log_context.job_id,
        log_context.page_number,
        attempt_number,
        stage_call.retry_limits.max_attempts,
    )


def _log_failed_attempt(
    *,
    log_context: StageCallLogContext,
    attempt_number: int,
    error: LlmCallError | InvalidLlmOutputError,
) -> None:
    """Log why an attempt failed: invalid output, or the type of the call error."""
    is_invalid_output = isinstance(error, InvalidLlmOutputError)
    outcome = INVALID_OUTPUT_OUTCOME if is_invalid_output else type(error).__name__
    _log_attempt_outcome(log_context=log_context, attempt_number=attempt_number, outcome=outcome)


def _log_attempt_outcome(
    *, log_context: StageCallLogContext, attempt_number: int, outcome: str
) -> None:
    """Log how an attempt ended, never the output itself. The client logs model and tokens."""
    logger.info(
        "Stage attempt finished stage=%s job_id=%s page_number=%d attempt=%d outcome=%s",
        log_context.stage_name,
        log_context.job_id,
        log_context.page_number,
        attempt_number,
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
    """Write a validation error location like `staves.0.performers`."""
    location_parts = [str(part) for part in location]
    return ".".join(location_parts)

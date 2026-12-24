"""The transcription stage: read one page image with the AI, with retries and a token budget.

See the transcription stage in docs/spec/modules/transcription.md and the flow on
docs/spec/stages/3-transcription.md. The stage builds the request from the versioned prompt and
validates the output; `app.llm.calls.stage_call` owns the retries and the budget checks.
Looking up and
storing results is the transcription service's job.
"""

import logging
from dataclasses import dataclass
from functools import partial

from app.llm.calls.call_provenance import (
    LlmCallProvenance,
)
from app.llm.calls.client import (
    LlmClient,
)
from app.llm.calls.errors import (
    InvalidLlmOutputError,
)
from app.llm.calls.stage_call import (
    RetryLimits,
    StageCall,
    StageCallLogContext,
    run_stage_call,
    validated_output_from_text,
)
from app.llm.transcription.conversion.box_repair import (
    output_text_with_repaired_boxes,
)
from app.llm.transcription.conversion.page_conversion import (
    UnconvertibleAiOutputError,
)
from app.llm.transcription.conversion.short_answer_conversion import (
    voiced_output_from_short_answer,
)
from app.llm.transcription.conversion.voiced_page_conversion import (
    require_voiced_output_converts,
)
from app.llm.transcription.notes.page_request import (
    PageTranscriptionRequest,
)
from app.llm.transcription.notes.voiced_request import (
    transcription_schema_version,
    voiced_llm_request_for_page,
)
from app.llm.transcription.schemas.short_answer_schema import (
    ShortPageOutput,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    VoicedPageOutput,
)

logger = logging.getLogger(__name__)

TRANSCRIPTION_STAGE_NAME = "transcription"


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

    output: VoicedPageOutput
    schema_version: int
    provenance: LlmCallProvenance
    short_answer: ShortPageOutput | None = None
    """The answer as the AI gave it, when it was asked in the short format."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PageAnswer:
    """A validated answer of either format, as page output."""

    output: VoicedPageOutput
    short_answer: ShortPageOutput | None


async def run_transcription_stage(
    *, request: PageTranscriptionRequest, client: LlmClient
) -> StoredTranscription:
    """Read one page, with the retries and budget checks of `run_stage_call`.

    Raises:
        SheetBudgetExceededError: The budget had no tokens left before an attempt.
        TransientLlmError: The last attempt timed out or hit a server error.
        InvalidLlmOutputError: The last attempt's output did not match the schema.
        LlmCallError: Any other failed call, for example a refusal, raised at once.
    """
    stage_call = StageCall(
        llm_request=voiced_llm_request_for_page(page_request=request),
        read_output=partial(page_answer_from_text, short_answers=request.settings.short_answers),
        retry_limits=RetryLimits(
            max_attempts=request.settings.max_attempts,
            base_delay_seconds=request.settings.retry_base_delay_seconds,
        ),
        budget=request.budget,
        log_context=StageCallLogContext(
            stage_name=TRANSCRIPTION_STAGE_NAME,
            job_id=request.job_id,
            page_number=request.page_number,
        ),
    )
    answer = await run_stage_call(stage_call=stage_call, client=client)
    return StoredTranscription(
        output=answer.output.output,
        schema_version=transcription_schema_version(settings=request.settings),
        provenance=answer.provenance,
        short_answer=answer.output.short_answer,
    )


def page_answer_from_text(output_text: str, *, short_answers: bool) -> PageAnswer:
    """Validate the raw JSON output of the format that was asked for.

    Raises:
        InvalidLlmOutputError: As `page_output_from_text` and `short_page_answer_from_text`.
    """
    if short_answers:
        return short_page_answer_from_text(output_text)
    return PageAnswer(output=page_output_from_text(output_text), short_answer=None)


def short_page_answer_from_text(output_text: str) -> PageAnswer:
    """Validate an answer in the short format and convert it into the page output.

    Raises:
        InvalidLlmOutputError: The text is not JSON, does not match the schema, holds too many
            events that cannot be understood, or does not convert into a page of the score.
    """
    short_answer = validated_output_from_text(output_text=output_text, output_model=ShortPageOutput)
    output = voiced_output_from_short_answer(short_answer)
    _require_output_converts(output)
    return PageAnswer(output=output, short_answer=short_answer)


def page_output_from_text(output_text: str) -> VoicedPageOutput:
    """Validate the raw JSON output against the page schema and the score model.

    An output the score model rejects counts as invalid output too, so the stage retries it
    and never stores it.

    Raises:
        InvalidLlmOutputError: The text is not JSON, does not match the schema, or does not
            convert into a page of the score model.
    """
    output = validated_output_from_text(
        output_text=output_text_with_repaired_boxes(output_text), output_model=VoicedPageOutput
    )
    _require_output_converts(output)
    return output


def _require_output_converts(output: VoicedPageOutput) -> None:
    """Raise `InvalidLlmOutputError` when the score model rejects the output."""
    try:
        require_voiced_output_converts(output)
    except UnconvertibleAiOutputError as error:
        logger.warning("AI output does not convert: %s", error)
        raise InvalidLlmOutputError(message="The AI output does not fit the score model.") from None

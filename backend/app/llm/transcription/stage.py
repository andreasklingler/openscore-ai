"""The transcription stage: read one page image with the AI, with retries and a token budget.

See the transcription stage in docs/spec/modules/transcription.md and the flow on
docs/spec/stages/3-transcription.md. The stage builds the request from the versioned prompt and
validates the output; `app.llm.stage_call` owns the retries and the budget checks. Looking up and
storing results is the transcription service's job.
"""

import logging
from dataclasses import dataclass

from app.llm.call_provenance import LlmCallProvenance
from app.llm.client import LlmClient, LlmRequest
from app.llm.errors import InvalidLlmOutputError
from app.llm.stage_call import (
    RetryLimits,
    StageCall,
    StageCallLogContext,
    run_stage_call,
    validated_output_from_text,
)
from app.llm.transcription.marked_output_schema import MarkedPageOutput
from app.llm.transcription.marked_page_conversion import require_marked_output_converts
from app.llm.transcription.marked_request import marked_llm_request_for_page
from app.llm.transcription.page_conversion import UnconvertibleAiOutputError
from app.llm.transcription.page_request import PageTranscriptionRequest
from app.llm.transcription.reading_format import PageReading, schema_version_of_new_reading
from app.llm.transcription.voiced_output_schema import VoicedPageOutput
from app.llm.transcription.voiced_page_conversion import require_voiced_output_converts
from app.llm.transcription.voiced_request import voiced_llm_request_for_page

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

    output: PageReading
    schema_version: int
    provenance: LlmCallProvenance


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
    read_marks = request.settings.read_marks
    stage_call = StageCall[PageReading](
        llm_request=_llm_request_for_page(request),
        read_output=marked_page_output_from_text if read_marks else page_output_from_text,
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
        output=answer.output,
        schema_version=schema_version_of_new_reading(read_marks=read_marks),
        provenance=answer.provenance,
    )


def _llm_request_for_page(request: PageTranscriptionRequest) -> LlmRequest:
    if request.settings.read_marks:
        return marked_llm_request_for_page(page_request=request)
    return voiced_llm_request_for_page(page_request=request)


def page_output_from_text(output_text: str) -> VoicedPageOutput:
    """Validate the raw JSON output against the page schema and the score model.

    An output the score model rejects counts as invalid output too, so the stage retries it
    and never stores it.

    Raises:
        InvalidLlmOutputError: The text is not JSON, does not match the schema, or does not
            convert into a page of the score model.
    """
    output = validated_output_from_text(output_text=output_text, output_model=VoicedPageOutput)
    try:
        require_voiced_output_converts(output)
    except UnconvertibleAiOutputError as error:
        logger.warning("AI output does not convert: %s", error)
        raise InvalidLlmOutputError(message="The AI output does not fit the score model.") from None
    return output


def marked_page_output_from_text(output_text: str) -> MarkedPageOutput:
    """As `page_output_from_text`, for a reading with marks."""
    output = validated_output_from_text(output_text=output_text, output_model=MarkedPageOutput)
    try:
        require_marked_output_converts(output)
    except UnconvertibleAiOutputError as error:
        logger.warning("AI output does not convert: %s", error)
        raise InvalidLlmOutputError(message="The AI output does not fit the score model.") from None
    return output

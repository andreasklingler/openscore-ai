"""The marks stage: ask the AI for the marks on a page whose notes were already read."""

import logging
from dataclasses import dataclass

from app.llm.calls.call_provenance import LlmCallProvenance
from app.llm.calls.client import LlmClient
from app.llm.calls.errors import InvalidLlmOutputError
from app.llm.calls.stage_call import (
    RetryLimits,
    StageCall,
    StageCallLogContext,
    run_stage_call,
    validated_output_from_text,
)
from app.llm.transcription.conversion.marked_page_conversion import require_marked_output_converts
from app.llm.transcription.conversion.page_conversion import UnconvertibleAiOutputError
from app.llm.transcription.marks.marks_merge import marked_output_of_notes_and_marks
from app.llm.transcription.marks.marks_output_schema import MarksPageOutput
from app.llm.transcription.marks.marks_request import marks_llm_request_for_page
from app.llm.transcription.marks.short_marks_conversion import marks_output_from_short_answer
from app.llm.transcription.marks.short_marks_schema import ShortMarksPageOutput
from app.llm.transcription.notes.page_request import PageTranscriptionRequest
from app.llm.transcription.schemas.voiced_output_schema import VoicedPageOutput

logger = logging.getLogger(__name__)

MARKS_STAGE_NAME = "marks"


@dataclass(frozen=True, slots=True, kw_only=True)
class PageMarks:
    """The validated marks answer for one page, as it is stored.

    Attributes:
        output: The validated AI output.
        provenance: The call that produced the output.
        short_answer: The short answer the output was converted from, if it was one.
    """

    output: MarksPageOutput
    provenance: LlmCallProvenance
    short_answer: ShortMarksPageOutput | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class MarksAnswer:
    """A validated marks answer of either format."""

    output: MarksPageOutput
    short_answer: ShortMarksPageOutput | None


async def run_marks_stage(
    *, request: PageTranscriptionRequest, notes: VoicedPageOutput, client: LlmClient
) -> PageMarks:
    """Read the marks of one page, with the retries and budget checks of `run_stage_call`.

    Raises:
        SheetBudgetExceededError: The budget had no tokens left before an attempt.
        TransientLlmError: The last attempt timed out or hit a server error.
        InvalidLlmOutputError: The last attempt's output did not match the schema, or its marks
            do not fit the score model.
        LlmCallError: Any other failed call, for example a refusal, raised at once.
    """

    def marks_from_text(output_text: str) -> MarksAnswer:
        answer = marks_answer_from_text(
            output_text, is_short=request.settings.short_marks_and_lyrics
        )
        _require_marks_convert(notes=notes, marks=answer.output)
        return answer

    stage_call = StageCall(
        llm_request=marks_llm_request_for_page(page_request=request, notes=notes),
        read_output=marks_from_text,
        retry_limits=RetryLimits(
            max_attempts=request.settings.max_attempts,
            base_delay_seconds=request.settings.retry_base_delay_seconds,
        ),
        budget=request.budget,
        log_context=StageCallLogContext(
            stage_name=MARKS_STAGE_NAME,
            job_id=request.job_id,
            page_number=request.page_number,
        ),
    )
    answer = await run_stage_call(stage_call=stage_call, client=client)
    return PageMarks(
        output=answer.output.output,
        provenance=answer.provenance,
        short_answer=answer.output.short_answer,
    )


def marks_answer_from_text(output_text: str, *, is_short: bool) -> MarksAnswer:
    """Validate the raw JSON of a marks answer in the format that was asked for.

    Raises:
        InvalidLlmOutputError: The text is not JSON, does not match the schema, or holds too many
            parts that cannot be understood.
    """
    if not is_short:
        marks = validated_output_from_text(output_text=output_text, output_model=MarksPageOutput)
        return MarksAnswer(output=marks, short_answer=None)
    short_answer = validated_output_from_text(
        output_text=output_text, output_model=ShortMarksPageOutput
    )
    marks = marks_output_from_short_answer(short_answer)
    return MarksAnswer(output=marks, short_answer=short_answer)


def _require_marks_convert(*, notes: VoicedPageOutput, marks: MarksPageOutput) -> None:
    try:
        require_marked_output_converts(marked_output_of_notes_and_marks(notes=notes, marks=marks))
    except UnconvertibleAiOutputError as error:
        logger.warning("AI marks do not convert: %s", error)
        raise InvalidLlmOutputError(message="The AI marks do not fit the score model.") from None

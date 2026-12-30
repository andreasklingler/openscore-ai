"""The lyrics stage: ask the AI for the sung words of a page whose notes were already read."""

from dataclasses import dataclass

from app.llm.calls.call_provenance import LlmCallProvenance
from app.llm.calls.client import LlmClient
from app.llm.calls.stage_call import (
    RetryLimits,
    StageCall,
    StageCallLogContext,
    run_stage_call,
    validated_output_from_text,
)
from app.llm.transcription.lyrics.lyrics_output_schema import LyricsPageOutput
from app.llm.transcription.lyrics.lyrics_request import SungPage, lyrics_llm_request_for_page
from app.llm.transcription.lyrics.short_lyrics_conversion import lyrics_output_from_short_answer
from app.llm.transcription.lyrics.short_lyrics_schema import ShortLyricsPageOutput
from app.llm.transcription.notes.page_request import PageTranscriptionRequest

LYRICS_STAGE_NAME = "lyrics"


@dataclass(frozen=True, slots=True, kw_only=True)
class PageLyrics:
    """The validated lyrics answer for one page, as it is stored.

    Attributes:
        output: The validated AI output.
        provenance: The call that produced the output.
        short_answer: The short answer the output was converted from, if it was one.
    """

    output: LyricsPageOutput
    provenance: LlmCallProvenance
    short_answer: ShortLyricsPageOutput | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class LyricsAnswer:
    """A validated lyrics answer of either format."""

    output: LyricsPageOutput
    short_answer: ShortLyricsPageOutput | None


async def run_lyrics_stage(
    *, request: PageTranscriptionRequest, page: SungPage, client: LlmClient
) -> PageLyrics:
    """Read the words of one page, with the retries and budget checks of `run_stage_call`.

    Raises:
        SheetBudgetExceededError: The budget had no tokens left before an attempt.
        TransientLlmError: The last attempt timed out or hit a server error.
        InvalidLlmOutputError: The last attempt's output did not match the schema.
        LlmCallError: Any other failed call, for example a refusal, raised at once.
    """

    def lyrics_from_text(output_text: str) -> LyricsAnswer:
        return lyrics_answer_from_text(
            output_text, is_short=request.settings.short_marks_and_lyrics
        )

    stage_call = StageCall(
        llm_request=lyrics_llm_request_for_page(page_request=request, page=page),
        read_output=lyrics_from_text,
        retry_limits=RetryLimits(
            max_attempts=request.settings.max_attempts,
            base_delay_seconds=request.settings.retry_base_delay_seconds,
        ),
        budget=request.budget,
        log_context=StageCallLogContext(
            stage_name=LYRICS_STAGE_NAME,
            job_id=request.job_id,
            page_number=request.page_number,
        ),
    )
    answer = await run_stage_call(stage_call=stage_call, client=client)
    return PageLyrics(
        output=answer.output.output,
        provenance=answer.provenance,
        short_answer=answer.output.short_answer,
    )


def lyrics_answer_from_text(output_text: str, *, is_short: bool) -> LyricsAnswer:
    """Validate the raw JSON of a lyrics answer in the format that was asked for.

    Raises:
        InvalidLlmOutputError: The text is not JSON, does not match the schema, or holds too many
            parts that cannot be understood.
    """
    if not is_short:
        lyrics = validated_output_from_text(output_text=output_text, output_model=LyricsPageOutput)
        return LyricsAnswer(output=lyrics, short_answer=None)
    short_answer = validated_output_from_text(
        output_text=output_text, output_model=ShortLyricsPageOutput
    )
    lyrics = lyrics_output_from_short_answer(short_answer)
    return LyricsAnswer(output=lyrics, short_answer=short_answer)

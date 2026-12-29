"""The review stage: ask the AI about the doubts of one bar."""

from dataclasses import dataclass, field

from app.domain.jobs.job import JobId
from app.llm.calls.client import (
    ImageMediaType,
    LlmClient,
    LlmImage,
    LlmRequest,
    PromptVersion,
    ReasoningEffort,
)
from app.llm.calls.prompt_files import load_prompt_instructions
from app.llm.calls.sheet_budget import SheetBudget
from app.llm.calls.stage_call import (
    RetryLimits,
    StageAnswer,
    StageCall,
    StageCallLogContext,
    run_stage_call,
    validated_output_from_text,
)
from app.llm.review.output_schema import REVIEW_SCHEMA_NAME, BarReviewOutput, bar_review_json_schema

REVIEW_STAGE_NAME = "review"
REVIEW_PROMPT_VERSION = PromptVersion("review/v1")
PART_SHEET_REVIEW_PROMPT_VERSION = PromptVersion("review/part_sheet_v1")
"""For doubts from a part sheet, whose bar pictures follow the score's in the image."""
TOLD_REVIEW_PROMPT_VERSION = PromptVersion("review/told_v1")
"""For notes asked about because of something the user says about the bar."""


@dataclass(frozen=True, slots=True, kw_only=True)
class BarReviewSettings:
    """Model, parameters and limits of judging one bar."""

    model: str
    temperature: float | None
    reasoning_effort: ReasoningEffort | None
    max_output_tokens: int
    timeout_seconds: float
    max_attempts: int
    retry_base_delay_seconds: float


@dataclass(frozen=True, slots=True, kw_only=True)
class BarReviewRequest:
    """One bar to judge.

    Attributes:
        job_id: The job, for the log.
        page_number: The page the bar is on, for the log.
        question: The music and the doubts as text. Left out of `repr`: sheet contents.
        bar_image_png: The picture of the bar. Left out of `repr` likewise.
        settings: Model, parameters and limits.
        budget: The sheet's token budget.
        prompt_version: The instructions, which depend on what the picture holds.
    """

    job_id: JobId
    page_number: int
    question: str = field(repr=False)
    bar_image_png: bytes = field(repr=False)
    settings: BarReviewSettings
    budget: SheetBudget
    prompt_version: PromptVersion = REVIEW_PROMPT_VERSION


async def run_bar_review(
    *, request: BarReviewRequest, client: LlmClient
) -> StageAnswer[BarReviewOutput]:
    """Judge one bar, with the retries and budget checks of `run_stage_call`.

    Raises:
        SheetBudgetExceededError: The budget had no tokens left before an attempt.
        TransientLlmError: The last attempt timed out or hit a server error.
        InvalidLlmOutputError: The last attempt's output did not match the schema.
        LlmCallError: Any other failed call, for example a refusal, raised at once.
    """
    settings = request.settings
    llm_request = LlmRequest(
        model=settings.model,
        temperature=settings.temperature,
        reasoning_effort=settings.reasoning_effort,
        prompt_version=request.prompt_version,
        instructions=load_prompt_instructions(prompt_version=request.prompt_version),
        page_image=LlmImage(media_type=ImageMediaType.PNG, data=request.bar_image_png),
        input_text=request.question,
        output_schema_name=REVIEW_SCHEMA_NAME,
        output_json_schema=bar_review_json_schema(),
        max_output_tokens=settings.max_output_tokens,
        timeout_seconds=settings.timeout_seconds,
    )

    def output_from_text(output_text: str) -> BarReviewOutput:
        return validated_output_from_text(output_text=output_text, output_model=BarReviewOutput)

    stage_call = StageCall(
        llm_request=llm_request,
        read_output=output_from_text,
        retry_limits=RetryLimits(
            max_attempts=settings.max_attempts,
            base_delay_seconds=settings.retry_base_delay_seconds,
        ),
        budget=request.budget,
        log_context=StageCallLogContext(
            stage_name=REVIEW_STAGE_NAME,
            job_id=request.job_id,
            page_number=request.page_number,
        ),
    )
    return await run_stage_call(stage_call=stage_call, client=client)

"""The survey stage: ask a small model what is on one page, before any music is read.

See docs/spec/modules/survey.md. The stage builds the request from the versioned prompt and
validates the output; `app.llm.calls.stage_call` owns the retries and the budget checks.
Looking up and
storing answers is the sheet survey service's job.
"""

from dataclasses import dataclass, field

from app.domain.jobs.job import (
    JobId,
)
from app.domain.score.basics.provenance import (
    FIRST_PAGE_NUMBER,
)
from app.domain.shared.validation import (
    require_at_least,
)
from app.llm.calls.client import (
    ImageMediaType,
    LlmClient,
    LlmImage,
    LlmRequest,
    PromptVersion,
)
from app.llm.calls.prompt_files import (
    load_prompt_instructions,
)
from app.llm.calls.sheet_budget import (
    SheetBudget,
)
from app.llm.calls.stage_call import (
    StageAnswer,
    StageCall,
    StageCallLogContext,
    run_stage_call,
    validated_output_from_text,
)
from app.llm.survey.output_schema import (
    SURVEY_SCHEMA_NAME,
    SheetSurveyOutput,
    sheet_survey_json_schema,
)
from app.llm.survey.settings import (
    SurveySettings,
)

SURVEY_PROMPT_VERSION = PromptVersion("survey/v4")
SURVEY_STAGE_NAME = "survey"


@dataclass(frozen=True, slots=True, kw_only=True)
class PageSurveyRequest:
    """Everything needed to survey one page.

    Attributes:
        job_id: The job the page belongs to; logged around each attempt.
        page_number: The page in the uploaded PDF, counted from 1; logged around each attempt.
        page_image_png: The rendered page as PNG. Left out of `repr`, so it never ends up in
            a log.
        settings: Model, parameters and limits.
        budget: The sheet's token budget, asked before and updated after every attempt.
    """

    job_id: JobId
    page_number: int
    page_image_png: bytes = field(repr=False)
    settings: SurveySettings
    budget: SheetBudget

    def __post_init__(self) -> None:
        """Check that the page number is counted from 1."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )


async def run_survey_stage(
    *, request: PageSurveyRequest, client: LlmClient
) -> StageAnswer[SheetSurveyOutput]:
    """Survey one page, with the retries and budget checks of `run_stage_call`.

    Raises:
        SheetBudgetExceededError: The budget had no tokens left before an attempt.
        TransientLlmError: The last attempt timed out or hit a server error.
        InvalidLlmOutputError: The last attempt's output did not match the schema.
        LlmCallError: Any other failed call, for example a refusal, raised at once.
    """
    stage_call = StageCall(
        llm_request=llm_request_for_survey(survey_request=request),
        read_output=survey_output_from_text,
        retry_limits=request.settings.retry_limits,
        budget=request.budget,
        log_context=StageCallLogContext(
            stage_name=SURVEY_STAGE_NAME, job_id=request.job_id, page_number=request.page_number
        ),
    )
    return await run_stage_call(stage_call=stage_call, client=client)


def llm_request_for_survey(*, survey_request: PageSurveyRequest) -> LlmRequest:
    """Build the provider request from the prompt, the output schema and the settings."""
    settings = survey_request.settings
    return LlmRequest(
        model=settings.model,
        temperature=settings.temperature,
        reasoning_effort=settings.reasoning_effort,
        prompt_version=SURVEY_PROMPT_VERSION,
        instructions=load_prompt_instructions(prompt_version=SURVEY_PROMPT_VERSION),
        page_image=LlmImage(media_type=ImageMediaType.PNG, data=survey_request.page_image_png),
        output_schema_name=SURVEY_SCHEMA_NAME,
        output_json_schema=sheet_survey_json_schema(),
        max_output_tokens=settings.max_output_tokens,
        timeout_seconds=settings.timeout_seconds,
    )


def survey_output_from_text(output_text: str) -> SheetSurveyOutput:
    """Validate the raw JSON output, fresh from the AI or stored, against the survey schema.

    Raises:
        InvalidLlmOutputError: The text is not JSON or does not match the schema.
    """
    return validated_output_from_text(output_text=output_text, output_model=SheetSurveyOutput)

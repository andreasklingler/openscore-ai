"""Survey one evaluation sheet with the app's survey service and compare it with its key.

The survey looks at the same page as in the app, with the app's survey settings; a stored
answer is reused. Its tokens are reported apart from those of reading the pages.
"""

import logging
import uuid
from dataclasses import dataclass

from app.core.config import (
    AppSettings,
)
from app.domain.comparison.survey_comparison import (
    SurveyCounts,
    SurveyExpectation,
    compare_survey,
)
from app.domain.jobs.job import (
    JobId,
)
from app.llm.calls.errors import (
    InvalidLlmOutputError,
    LlmCallError,
    SheetBudgetExceededError,
)
from app.llm.calls.sheet_budget import (
    InMemorySheetBudget,
)
from app.llm.survey.settings import (
    survey_settings_from_app_settings,
)
from app.llm.survey.stage import (
    PageSurveyRequest,
)
from app.services.reading.sheet_transcription import (
    SheetPage,
)
from app.services.survey.sheet_survey import (
    SheetSurveyService,
)
from app.services.survey.sheet_survey_step import (
    page_to_survey,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class SurveyedSheet:
    """One sheet's survey, compared with its answer key.

    Attributes:
        counts: How well the survey fits.
        input_tokens: Input tokens of the call that made the answer, stored or new.
        output_tokens: Output tokens of that call.
        call_duration_seconds: How long it took; None for answers stored without it.
    """

    counts: SurveyCounts
    input_tokens: int
    output_tokens: int
    call_duration_seconds: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class SurveyEvaluator:
    """Surveys evaluation sheets."""

    sheet_survey: SheetSurveyService
    settings: AppSettings

    async def evaluate_survey(
        self, *, pages: tuple[SheetPage, ...], expectation: SurveyExpectation
    ) -> SurveyedSheet | None:
        """Survey the sheet and compare; None if the survey failed, as the app reads on then."""
        page = page_to_survey(pages=pages)
        request = PageSurveyRequest(
            job_id=JobId(uuid.uuid4()),
            page_number=page.page_number,
            page_image_png=page.png_bytes,
            settings=survey_settings_from_app_settings(settings=self.settings),
            budget=InMemorySheetBudget(
                token_limit=self.settings.sheet_token_limit, tokens_already_used=0
            ),
        )
        try:
            result = await self.sheet_survey.survey_page(request=request)
        except (LlmCallError, InvalidLlmOutputError, SheetBudgetExceededError) as error:
            logger.warning("Survey failed: %s", type(error).__name__)
            return None
        return SurveyedSheet(
            counts=compare_survey(survey=result.survey, expectation=expectation),
            input_tokens=result.provenance.input_tokens,
            output_tokens=result.provenance.output_tokens,
            call_duration_seconds=result.provenance.call_duration_seconds,
        )

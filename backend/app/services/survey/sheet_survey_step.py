"""The worker's survey step: a first look at a sheet before its pages are read.

It surveys one page, the first on which image analysis found staves, and hands back the key the
answer is stored under. The survey only helps the reading, so a failed one never fails the job.
See docs/spec/modules/survey.md.
"""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.job import (
    Job,
)
from app.llm.survey.settings import (
    survey_settings_from_app_settings,
)
from app.llm.survey.stage import (
    PageSurveyRequest,
)
from app.services.reading.job_transcription_progress import (
    JobTokenBudget,
    ModelTokenLimit,
)
from app.services.reading.sheet_transcription import (
    SheetPage,
)
from app.services.survey.sheet_survey import (
    SheetSurveyService,
)
from app.storage.repositories.stored_survey_repository import (
    survey_key_text,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetSurveyStepDependencies:
    """What the survey step needs.

    Attributes:
        session_factory: Opens the sessions that store the token count.
        settings: Survey settings and the sheet token limit.
        sheet_survey: Surveys a page, reusing a stored answer.
        event_loop_runner: The worker's event loop, which the AI client belongs to.
    """

    session_factory: sessionmaker[Session]
    settings: AppSettings
    sheet_survey: SheetSurveyService
    event_loop_runner: asyncio.Runner


class SheetSurveyStep:
    """Surveys the sheet of a job."""

    def __init__(self, *, dependencies: SheetSurveyStepDependencies) -> None:
        """Use the given database, settings, survey service and event loop."""
        self._session_factory = dependencies.session_factory
        self._settings = dependencies.settings
        self._sheet_survey = dependencies.sheet_survey
        self._event_loop_runner = dependencies.event_loop_runner

    def survey_sheet_and_return_key(self, *, job: Job, pages: Sequence[SheetPage]) -> str | None:
        """Survey the job's sheet and return the key of the stored answer.

        The call's tokens count toward the job's sheet budget. Returns None if the survey
        failed, so the sheet is read without one.

        Args:
            job: The job, as loaded just before the survey, with the tokens it used so far.
            pages: The job's prepared pages in page order, at least one.
        """
        page = page_to_survey(pages=pages)
        budget = JobTokenBudget(
            job=job,
            session_factory=self._session_factory,
            model_limit=ModelTokenLimit(
                model=self._settings.survey_model,
                token_limit=self._settings.sheet_token_limit,
            ),
        )
        request = PageSurveyRequest(
            job_id=job.id,
            page_number=page.page_number,
            page_image_png=page.png_bytes,
            settings=survey_settings_from_app_settings(settings=self._settings),
            budget=budget,
        )
        try:
            result = self._event_loop_runner.run(self._sheet_survey.survey_page(request=request))
        # The survey only helps the reading, so no error in it may cost the user the sheet.
        # Only the error type is logged: messages may describe sheet contents.
        except Exception as error:  # noqa: BLE001 - see the comment above
            logger.warning(
                "Job %s is read without a survey: %s on page %d",
                job.id,
                type(error).__name__,
                page.page_number,
            )
            return None
        return survey_key_text(result.cache_key)


def page_to_survey(*, pages: Sequence[SheetPage]) -> SheetPage:
    """The first page on which staves were found, or the first page if none has any.

    A title page or preface has no staves, so it is not surveyed.
    """
    for page in pages:
        if page.page_layout is not None and page.page_layout.systems:
            return page
    return pages[0]

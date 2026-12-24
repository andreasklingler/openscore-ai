"""The sheet survey service: survey one page, reusing the stored answer when there is one.

Job-independent, so the worker and the evaluation can share it. The caller chooses the page and
decides what a survey that failed means for the sheet. See docs/spec/modules/survey.md.
"""

import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.content_hash import (
    content_hash_of_bytes,
)
from app.domain.jobs.stored_surveys import (
    SurveyAlreadyStoredError,
    SurveyCacheKey,
)
from app.domain.sheet.sheet_survey import (
    SheetSurvey,
)
from app.llm.calls.call_provenance import (
    LlmCallProvenance,
)
from app.llm.calls.client import (
    LlmClient,
)
from app.llm.calls.stage_call import (
    StageAnswer,
)
from app.llm.survey.output_schema import (
    SheetSurveyOutput,
)
from app.llm.survey.stage import (
    PageSurveyRequest,
    run_survey_stage,
)
from app.llm.survey.stored_results import (
    survey_answer_from_record,
    survey_cache_key,
    survey_record_from_answer,
)
from app.llm.survey.survey_conversion import (
    sheet_survey_from_output,
)
from app.storage.repositories.stored_survey_repository import (
    StoredSurveyRepository,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class PageSurveyResult:
    """What surveying one page gave.

    Attributes:
        survey: What is on the page.
        cache_key: The key the answer is stored under, so a job can refer to it.
        provenance: The call that made the answer, with its tokens and duration, whether this
            run made it or another one.
        from_stored_answer: Whether a stored answer was found, so that no call was made.
    """

    survey: SheetSurvey
    cache_key: SurveyCacheKey
    provenance: LlmCallProvenance
    from_stored_answer: bool


class SheetSurveyService:
    """Surveys pages with the AI and keeps the answers."""

    def __init__(self, *, client: LlmClient, session_factory: sessionmaker[Session]) -> None:
        """Survey with `client`; find and store answers through sessions from `session_factory`.

        Each new answer is committed in its own transaction right after the call, so a paid
        answer is kept whatever happens next.
        """
        self._client = client
        self._session_factory = session_factory

    async def survey_page(self, *, request: PageSurveyRequest) -> PageSurveyResult:
        """Use the stored answer for this exact request, or ask the AI and store its answer.

        A stored answer is free: it neither asks nor changes the budget.

        Raises:
            SheetBudgetExceededError: The budget had no tokens left before an attempt.
            InvalidLlmOutputError: The last attempt's output, or the stored one, did not match
                the schema.
            LlmCallError: The call failed, after the retries when it was worth retrying.
        """
        cache_key = survey_cache_key(
            image_hash=content_hash_of_bytes(request.page_image_png),
            settings=request.settings,
            provider=self._client.provider,
        )
        stored_answer = self._find_stored_answer(cache_key)
        if stored_answer is None:
            new_answer = await run_survey_stage(request=request, client=self._client)
            answer = self._store_answer(cache_key=cache_key, new_answer=new_answer)
        else:
            answer = stored_answer
        from_stored_answer = stored_answer is not None
        logger.info(
            "Page surveyed job_id=%s page_number=%d from_stored_answer=%s",
            request.job_id,
            request.page_number,
            from_stored_answer,
        )
        return PageSurveyResult(
            survey=sheet_survey_from_output(output=answer.output),
            cache_key=cache_key,
            provenance=answer.provenance,
            from_stored_answer=from_stored_answer,
        )

    def _find_stored_answer(
        self, cache_key: SurveyCacheKey
    ) -> StageAnswer[SheetSurveyOutput] | None:
        """Return the stored answer for exactly this request, or None if there is none."""
        with self._session_factory() as session:
            record = StoredSurveyRepository(session=session).find_survey(cache_key)
        if record is None:
            return None
        return survey_answer_from_record(record=record)

    def _store_answer(
        self, *, cache_key: SurveyCacheKey, new_answer: StageAnswer[SheetSurveyOutput]
    ) -> StageAnswer[SheetSurveyOutput]:
        """Store a new answer in its own committed transaction and return the one now stored.

        If another run stored an answer under the same key first, that one is kept and returned,
        so the survey a caller works with is always the one its key leads to.
        """
        new_record = survey_record_from_answer(cache_key=cache_key, answer=new_answer)
        with self._session_factory() as session:
            repository = StoredSurveyRepository(session=session)
            try:
                repository.save_survey(new_record)
            except SurveyAlreadyStoredError:
                session.rollback()
                first_record = repository.find_survey(cache_key)
                if first_record is None:
                    raise
                logger.info("Another run stored this survey first; it is used")
                return survey_answer_from_record(record=first_record)
            session.commit()
        return new_answer

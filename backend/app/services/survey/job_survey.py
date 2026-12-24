"""Load what is known about a job's sheet before its pages: its survey and reading choice."""

import logging

from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    JobId,
)
from app.domain.sheet.sheet_survey import (
    SheetSurvey,
)
from app.llm.calls.errors import (
    InvalidLlmOutputError,
)
from app.llm.survey.stored_results import (
    survey_answer_from_record,
)
from app.llm.survey.survey_conversion import (
    sheet_survey_from_output,
)
from app.services.reading.sheet_arrangement import (
    SheetKnowledge,
)
from app.storage.repositories.job_repository import (
    JobRepository,
)
from app.storage.repositories.reading_choice_repository import (
    ReadingChoiceRepository,
)
from app.storage.repositories.stored_survey_repository import (
    StoredSurveyRepository,
)

logger = logging.getLogger(__name__)


def load_sheet_knowledge(*, session: Session, job_id: JobId) -> SheetKnowledge:
    """Return the job's survey and confirmed choice, as far as it has them."""
    return SheetKnowledge(
        survey=load_job_survey(session=session, job_id=job_id),
        choice=ReadingChoiceRepository(session=session).find_choice(job_id),
    )


def load_job_survey(*, session: Session, job_id: JobId) -> SheetSurvey | None:
    """Return the job's survey, or None if it has none that can be used.

    A survey of a page without staves says nothing about the parts, but its title, composer and
    date still count, so it is returned too.
    """
    survey_key = JobRepository(session=session).get_survey_key(job_id)
    if survey_key is None:
        return None
    record = StoredSurveyRepository(session=session).find_survey_by_key_text(survey_key)
    if record is None:
        logger.warning("Job %s refers to a survey that is not stored", job_id)
        return None
    try:
        answer = survey_answer_from_record(record=record)
    except InvalidLlmOutputError:
        logger.warning("Job %s has a stored survey that no longer fits the schema", job_id)
        return None
    return sheet_survey_from_output(output=answer.output)

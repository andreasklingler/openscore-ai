"""The confirm step's use cases: show what the sheet survey found and store the user's answer."""

<<<<<<< HEAD
from dataclasses import dataclass
=======
>>>>>>> origin/main
from http import HTTPStatus

from sqlalchemy.orm import Session, sessionmaker

from app.domain.errors import ErrorCode, OpenScoreError
from app.domain.jobs import JobId, JobState
from app.domain.reading_choice import ReadingChoice
<<<<<<< HEAD
from app.domain.score.provenance import FIRST_PAGE_NUMBER
from app.domain.sheet_survey import SheetSurvey
from app.services.job_survey import load_job_survey
from app.storage.job_repository import JobRepository
from app.storage.page_repository import PageRepository, page_key_of
=======
from app.domain.sheet_survey import SheetSurvey
from app.services.job_survey import load_job_survey
from app.storage.job_repository import JobRepository
>>>>>>> origin/main
from app.storage.reading_choice_repository import ReadingChoiceRepository


class SurveyNotFoundError(OpenScoreError):
    """The job has no sheet survey: it failed, or has not run yet."""

    error_code = ErrorCode.NOT_FOUND
    http_status = HTTPStatus.NOT_FOUND


<<<<<<< HEAD
@dataclass(frozen=True, slots=True, kw_only=True)
class SurveyedSheet:
    """A job's survey and the page it looked at."""

    survey: SheetSurvey
    page_number: int


=======
>>>>>>> origin/main
class ReadingChoiceService:
    """Reads a job's survey and stores its confirmed reading choice."""

    def __init__(self, *, session_factory: sessionmaker[Session]) -> None:
        """Work in the database of `session_factory`."""
        self._session_factory = session_factory

<<<<<<< HEAD
    def get_survey(self, job_id: JobId) -> SurveyedSheet:
=======
    def get_survey(self, job_id: JobId) -> SheetSurvey:
>>>>>>> origin/main
        """Return what the survey found on the job's sheet.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            SurveyNotFoundError: If the job has no survey.
        """
        with self._session_factory() as session:
            JobRepository(session=session).get_job(job_id)
            survey = load_job_survey(session=session, job_id=job_id)
<<<<<<< HEAD
            if survey is None:
                raise SurveyNotFoundError(message="This sheet has no first look to confirm.")
            page_number = _surveyed_page_number(session=session, job_id=job_id)
        return SurveyedSheet(survey=survey, page_number=page_number)
=======
        if survey is None:
            raise SurveyNotFoundError(message="This sheet has no first look to confirm.")
        return survey
>>>>>>> origin/main

    def confirm(self, *, job_id: JobId, choice: ReadingChoice) -> None:
        """Store the choice of a waiting job; the worker then reads it.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job is not waiting for a choice.
        """
        with self._session_factory() as session:
            # Moving to the same state takes the write lock, so the worker cannot claim the
            # job between this check and the save.
            JobRepository(session=session).move_job_from_state(
                job_id=job_id,
                from_state=JobState.AWAITING_CHOICE,
                to_state=JobState.AWAITING_CHOICE,
            )
            ReadingChoiceRepository(session=session).save_choice(job_id=job_id, choice=choice)
            session.commit()
<<<<<<< HEAD


def _surveyed_page_number(*, session: Session, job_id: JobId) -> int:
    """The page the survey looked at, by the worker's rule (see `page_to_survey`)."""
    page_repository = PageRepository(session=session)
    pages = page_repository.list_pages(job_id)
    for page in pages:
        page_layout = page_repository.get_page_layout(page_key_of(page))
        if page_layout is not None and page_layout.systems:
            return page.page_number
    return FIRST_PAGE_NUMBER
=======
>>>>>>> origin/main

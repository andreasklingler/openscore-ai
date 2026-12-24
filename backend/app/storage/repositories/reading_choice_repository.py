"""Save and load the confirmed reading choice of a job in the `reading_choices` table."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    JobId,
)
from app.domain.sheet.reading_choice import (
    ReadingChoice,
)
from app.storage.engine.tables import (
    ReadingChoiceRow,
)
from app.storage.formats.stored_reading_choice import (
    reading_choice_from_stored_json,
    stored_json_from_reading_choice,
)


class ReadingChoiceRepository:
    """Saves and finds reading choices. Flushes, but never commits: the caller does."""

    def __init__(self, *, session: Session) -> None:
        """Use `session` for every query."""
        self._session = session

    def save_choice(self, *, job_id: JobId, choice: ReadingChoice) -> None:
        """Store the job's choice, replacing an earlier one."""
        stored_json = stored_json_from_reading_choice(choice)
        self._session.merge(ReadingChoiceRow(job_id=job_id, stored_choice_json=stored_json))
        self._session.flush()

    def find_choice(self, job_id: JobId) -> ReadingChoice | None:
        """The job's confirmed choice, or None if the user confirmed none."""
        row = self._session.get(ReadingChoiceRow, job_id)
        if row is None:
            return None
        return reading_choice_from_stored_json(row.stored_choice_json)

    def has_choice(self, job_id: JobId) -> bool:
        """Whether the job has a confirmed choice, without reading it."""
        query = select(ReadingChoiceRow.job_id).where(ReadingChoiceRow.job_id == job_id)
        return self._session.scalars(query).one_or_none() is not None

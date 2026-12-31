"""Work out a writer's habits from what the user corrected in the writer's other pieces."""

from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION, ScoreVersion
from app.domain.jobs.writer import JobWriter
from app.domain.learning.habit_descriptions import describe_habit
from app.domain.learning.misreads import (
    CorrectedPiece,
    MisreadKind,
    habits_among,
    misreads_of_piece,
)
from app.services.common.musicxml_cache import accepted_decisions_of
from app.storage.repositories.job_writer_repository import JobWriterRepository
from app.storage.repositories.review_decision_repository import ReviewDecisionRepository
from app.storage.repositories.score_version_repository import ScoreVersionRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class _KnownMisreads:
    score_version: ScoreVersion
    misreads: tuple[MisreadKind, ...]


class WriterHabitReader:
    """Reads habits; keeps each piece's misreadings until its score changes."""

    def __init__(self) -> None:
        """Start with nothing kept."""
        self._known_misreads: dict[JobId, _KnownMisreads] = {}

    def habits_for_job(self, *, session: Session, job_id: JobId) -> frozenset[MisreadKind]:
        """The habits to look out for in a job: none without a writer or when switched off."""
        writer = JobWriterRepository(session=session).get_writer(job_id)
        if writer.name is None or not writer.checks_habits:
            return frozenset()
        return self.habits_of_writer(session=session, name=writer.name, apart_from_job_id=job_id)

    def habits_of_writer(
        self, *, session: Session, name: str, apart_from_job_id: JobId
    ) -> frozenset[MisreadKind]:
        """The writer's habits, learned from every other piece in that handwriting."""
        job_ids = JobWriterRepository(session=session).list_job_ids_of_writer(name)
        misreads: list[MisreadKind] = []
        for job_id in job_ids:
            if job_id != apart_from_job_id:
                misreads.extend(self._misreads_of_job(session=session, job_id=job_id))
        return habits_among(misreads)

    def _misreads_of_job(self, *, session: Session, job_id: JobId) -> tuple[MisreadKind, ...]:
        score_versions = ScoreVersionRepository(session=session)
        current_number = score_versions.get_current_version_number(job_id)
        if current_number is None or current_number == FIRST_SCORE_VERSION:
            return ()
        known = self._known_misreads.get(job_id)
        if known is not None and known.score_version == current_number:
            return known.misreads
        decisions = ReviewDecisionRepository(session=session).list_decisions(job_id)
        first = score_versions.get_version(job_id=job_id, version=FIRST_SCORE_VERSION)
        latest = score_versions.get_version(job_id=job_id, version=current_number)
        piece = CorrectedPiece(
            first_reading=first.score,
            latest=latest.score,
            accepted_decisions=accepted_decisions_of(decisions),
        )
        misreads = misreads_of_piece(piece)
        self._known_misreads[job_id] = _KnownMisreads(
            score_version=current_number, misreads=misreads
        )
        return misreads


@dataclass(frozen=True, slots=True, kw_only=True)
class WriterOverview:
    """A job's writer with what the screen offers and shows about writers."""

    writer: JobWriter
    known_names: tuple[str, ...]
    habits: tuple[str, ...]
    """The writer's habits in words, also while they are not checked."""


class WriterService:
    """Show and change whose handwriting a piece is in."""

    def __init__(self, *, session_factory: sessionmaker[Session]) -> None:
        """Use `session_factory` for the database."""
        self._session_factory = session_factory
        self._habit_reader = WriterHabitReader()

    def overview(self, job_id: JobId) -> WriterOverview:
        """Raises `JobNotFoundError` if there is no job with `job_id`."""
        with self._session_factory() as session:
            writers = JobWriterRepository(session=session)
            writer = writers.get_writer(job_id)
            habits: frozenset[MisreadKind] = frozenset()
            if writer.name is not None:
                habits = self._habit_reader.habits_of_writer(
                    session=session, name=writer.name, apart_from_job_id=job_id
                )
            return WriterOverview(
                writer=writer,
                known_names=tuple(writers.list_writer_names()),
                habits=tuple(describe_habit(habit) for habit in sorted(habits)),
            )

    def set_writer(self, *, job_id: JobId, writer: JobWriter) -> None:
        """Raises `JobNotFoundError` if there is no job with `job_id`."""
        with self._session_factory() as session:
            JobWriterRepository(session=session).set_writer(job_id=job_id, writer=writer)
            session.commit()

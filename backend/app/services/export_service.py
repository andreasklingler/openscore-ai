"""Export use case of the API: a reviewed job as a MusicXML, MIDI or PDF file to download.

Files are made on demand from the job's last score version and not stored; making them is fast.
"""

from dataclasses import dataclass
from typing import assert_never

from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.export_files import ExportFormat, export_file_name
from app.domain.jobs.job import JobId, JobState, require_job_state_in
from app.domain.score.score import Score
from app.exporters.midi_settings import MidiSettings
from app.exporters.music21_export import (
    midi_from_score,
    musicxml_for_engraving_from_score,
    musicxml_from_score,
)
from app.exporters.pdf_export import pdf_from_musicxml
from app.storage.job_repository import JobRepository
from app.storage.score_version_repository import ScoreVersionRepository

EXPORTABLE_JOB_STATES = frozenset({JobState.REVIEWED})
"""States in which a job can be downloaded: only after the review is finished."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ExportedFile:
    """A file made from a job's score, ready to download.

    Attributes:
        export_format: The file's format.
        file_name: The name to save the file under, made from the upload's name.
        content: The file's bytes.
    """

    export_format: ExportFormat
    file_name: str
    content: bytes


@dataclass(frozen=True, slots=True, kw_only=True)
class _ReviewedScore:
    """What an export is made from, as loaded from the database."""

    upload_file_name: str
    score: Score


class ExportService:
    """Makes the files a reviewed job can be downloaded as."""

    def __init__(
        self, *, session_factory: sessionmaker[Session], midi_settings: MidiSettings
    ) -> None:
        """Use `session_factory` for the database and `midi_settings` for tempo and sound."""
        self._session_factory = session_factory
        self._midi_settings = midi_settings

    def export_job(self, *, job_id: JobId, export_format: ExportFormat) -> ExportedFile:
        """Make a file in `export_format` from the job's last score version.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job is not `reviewed`.
        """
        reviewed_score = self._load_reviewed_score(job_id)
        content = self._file_content(score=reviewed_score.score, export_format=export_format)
        file_name = export_file_name(
            upload_file_name=reviewed_score.upload_file_name, export_format=export_format
        )
        return ExportedFile(export_format=export_format, file_name=file_name, content=content)

    def _load_reviewed_score(self, job_id: JobId) -> _ReviewedScore:
        """Load the job's upload name and last score version; the job must be `reviewed`."""
        with self._session_factory() as session:
            job = JobRepository(session=session).get_job(job_id)
            require_job_state_in(job=job, allowed_states=EXPORTABLE_JOB_STATES)
            last_version = ScoreVersionRepository(session=session).get_current_version(job_id)
        return _ReviewedScore(upload_file_name=job.upload_file_name, score=last_version.score)

    def _file_content(self, *, score: Score, export_format: ExportFormat) -> bytes:
        """Write `score` in `export_format`."""
        match export_format:
            case ExportFormat.MUSICXML:
                return musicxml_from_score(score)
            case ExportFormat.MIDI:
                return midi_from_score(score=score, settings=self._midi_settings)
            case ExportFormat.PDF:
                return pdf_from_musicxml(musicxml_for_engraving_from_score(score))
            case _:
                assert_never(export_format)

"""Export use case of the API: a job's score as a MusicXML, MIDI or PDF file to download.

Files are made on demand from the job's last score version and not stored; making them is fast.
"""

from dataclasses import dataclass
from typing import assert_never

from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.export_files import ExportFormat, export_file_name
from app.domain.jobs.job import JobId, JobState, require_job_state_in
from app.domain.part_sheets.review_layer import score_with_sheet_words
from app.domain.review.automatic_corrections import apply_automatic_corrections
from app.domain.review.pre_correction import unconfirmed_corrected_element_ids
from app.domain.score.element_id import ElementId
from app.domain.score.score import Score
from app.exporters.midi_settings import MidiSettings
from app.exporters.music21_export import (
    midi_from_score,
    musicxml_for_engraving_from_score,
    musicxml_from_score,
)
from app.exporters.pdf_export import pdf_from_musicxml
from app.services.confirmed_part_sheets import load_confirmed_part_sheets
from app.storage.ai_resolution_repository import AiResolutionRepository
from app.storage.job_repository import JobRepository
from app.storage.review_decision_repository import ReviewDecisionRepository
from app.storage.score_version_repository import ScoreVersionRepository

EXPORTABLE_JOB_STATES = frozenset({JobState.READY_FOR_REVIEW, JobState.REVIEWED})
"""States in which a job can be downloaded: once it is read, also before the review is finished.

Not while a page is read again, because the score is about to change.
"""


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
class _ExportSource:
    """What an export is made from, as loaded from the database."""

    upload_file_name: str
    score: Score
    marked_element_ids: frozenset[ElementId]


class ExportService:
    """Makes the files a job can be downloaded as."""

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
            JobStateConflictError: If the job is not `ready_for_review` or `reviewed`.
        """
        export_source = self._load_export_source(job_id)
        content = self._file_content(export_source=export_source, export_format=export_format)
        file_name = export_file_name(
            upload_file_name=export_source.upload_file_name, export_format=export_format
        )
        return ExportedFile(export_format=export_format, file_name=file_name, content=content)

    def _load_export_source(self, job_id: JobId) -> _ExportSource:
        """Load the job's upload name and last score version; the job must be exportable."""
        with self._session_factory() as session:
            job = JobRepository(session=session).get_job(job_id)
            require_job_state_in(job=job, allowed_states=EXPORTABLE_JOB_STATES)
            last_version = ScoreVersionRepository(session=session).get_current_version(job_id)
            decisions = ReviewDecisionRepository(session=session).list_decisions(job_id)
            part_sheets = load_confirmed_part_sheets(session=session, job_id=job_id)
            resolutions = AiResolutionRepository(session=session).list_resolutions(job_id)
        corrected_score = apply_automatic_corrections(
            score=last_version.score, decisions=decisions, resolutions=resolutions
        ).score
        return _ExportSource(
            upload_file_name=job.upload_file_name,
            score=score_with_sheet_words(score=corrected_score, sheets=part_sheets),
            marked_element_ids=unconfirmed_corrected_element_ids(
                score=last_version.score, decisions=decisions
            ),
        )

    def _file_content(self, *, export_source: _ExportSource, export_format: ExportFormat) -> bytes:
        """Write the score in `export_format`; only the PDF marks corrected bars."""
        score = export_source.score
        match export_format:
            case ExportFormat.MUSICXML:
                return musicxml_from_score(score)
            case ExportFormat.MIDI:
                return midi_from_score(score=score, settings=self._midi_settings)
            case ExportFormat.PDF:
                engraving_musicxml = musicxml_for_engraving_from_score(
                    score, marked_element_ids=export_source.marked_element_ids
                )
                return pdf_from_musicxml(engraving_musicxml)
            case _:
                assert_never(export_format)

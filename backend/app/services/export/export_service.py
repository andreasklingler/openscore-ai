"""Export use case of the API: a job's score as a file to download, or as what it sounds like.

Files are made on demand from the job's last score version and not stored; making them is fast.
"""

from dataclasses import dataclass
from typing import assert_never

from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.export_files import ExportFormat, export_file_name
from app.domain.jobs.job import JobId, JobState, require_job_state_in
from app.domain.jobs.playback import Playback
from app.domain.library.labelled_score import renames_score, score_with_texts
from app.domain.library.piece import PieceTexts
from app.domain.review.corrections.automatic.automatic_corrections import (
    apply_automatic_corrections,
    marked_element_ids,
)
from app.domain.review.model.records.recorded_decisions import RecordedDecision
from app.domain.score.basics.element_id import ElementId
from app.domain.score.derived.range_warnings import range_warnings
from app.domain.score.derived.transposed_score import key_of_score, transposed_score
from app.domain.score.model.score import Score
from app.exporters.musicxml.music21_export import (
    midi_from_score,
    musicxml_for_engraving_from_score,
    musicxml_from_score,
)
from app.exporters.pdf.pdf_export import pdf_from_musicxml
from app.exporters.sound.midi_settings import MidiSettings
from app.exporters.sound.playback import playback_of_score
from app.services.common.confirmed_part_sheets import load_confirmed_part_sheets
from app.services.common.musicxml_cache import (
    MusicXmlCache,
    MusicXmlInputs,
    accepted_decisions_of,
    corrected_score_with_words,
)
from app.storage.labels.piece_label_repository import PieceLabelRepository
from app.storage.repositories.ai_resolution_repository import AiResolutionRepository
from app.storage.repositories.job_repository import JobRepository
from app.storage.repositories.review_decision_repository import ReviewDecisionRepository
from app.storage.repositories.score_version_repository import ScoreVersionRepository

EXPORTABLE_JOB_STATES = frozenset({JobState.READY_FOR_REVIEW})
"""States in which a job can be downloaded: once it is read, at any time.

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

    job_id: JobId
    upload_file_name: str
    musicxml_inputs: MusicXmlInputs
    decisions: tuple[RecordedDecision, ...]
    texts: PieceTexts


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoreToExport:
    """A job's score as it is downloaded, with the name of the upload it was read from."""

    score: Score
    upload_file_name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class TranspositionPreview:
    """What moving a job's score up or down would give.

    Attributes:
        key_before: Sharps (positive) or flats of the key the piece starts in.
        key_after: The same after the move.
        warnings: The voices that would leave their usual range, one sentence each.
    """

    key_before: int
    key_after: int
    warnings: tuple[str, ...]


class ExportService:
    """Makes the files a job can be downloaded as, and its playback."""

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        midi_settings: MidiSettings,
        musicxml_cache: MusicXmlCache,
    ) -> None:
        """Use `session_factory` for the database and `midi_settings` for tempo and sound.

        Pass the review's `musicxml_cache`, so a file it has shown is not written again.
        """
        self._musicxml_cache = musicxml_cache
        self._session_factory = session_factory
        self._midi_settings = midi_settings

    def export_job(
        self, *, job_id: JobId, export_format: ExportFormat, semitones: int = 0
    ) -> ExportedFile:
        """Make a file in `export_format` from the job's last score version.

        With `semitones`, the file holds the piece moved up or down; the stored score stays.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job is not `ready_for_review`.
        """
        export_source = self._load_export_source(job_id)
        if semitones == 0:
            content = self._file_content(export_source=export_source, export_format=export_format)
        else:
            content = self._transposed_content(
                export_source=export_source, export_format=export_format, semitones=semitones
            )
        file_name = export_file_name(
            upload_file_name=export_source.upload_file_name, export_format=export_format
        )
        return ExportedFile(export_format=export_format, file_name=file_name, content=content)

    def playback_of_job(self, *, job_id: JobId, semitones: int = 0) -> Playback:
        """What the job's last score version sounds like, as its MIDI file would.

        With `semitones`, the piece sounds moved up or down; the stored score stays.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job is not `ready_for_review`.
        """
        score = transposed_score(score=self.score_of_job(job_id).score, semitones=semitones)
        tempo = self._midi_settings.tempo_in_quarter_notes_per_minute
        return playback_of_score(score, quarter_notes_per_minute=tempo)

    def transposition_of_job(self, *, job_id: JobId, semitones: int) -> TranspositionPreview:
        """Return the keys and range warnings of the job's score moved by `semitones`.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job is not `ready_for_review`.
        """
        score = self.score_of_job(job_id).score
        moved_score = transposed_score(score=score, semitones=semitones)
        return TranspositionPreview(
            key_before=key_of_score(score).fifths,
            key_after=key_of_score(moved_score).fifths,
            warnings=range_warnings(moved_score),
        )

    def score_of_job(self, job_id: JobId) -> ScoreToExport:
        """Return the job's score with every correction applied, as downloads show it.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job is not `ready_for_review`.
        """
        export_source = self._load_export_source(job_id)
        return ScoreToExport(
            score=_downloaded_score(export_source),
            upload_file_name=export_source.upload_file_name,
        )

    def _load_export_source(self, job_id: JobId) -> _ExportSource:
        """Load the job's upload name and last score version; the job must be exportable."""
        with self._session_factory() as session:
            job = JobRepository(session=session).get_job(job_id)
            require_job_state_in(job=job, allowed_states=EXPORTABLE_JOB_STATES)
            last_version = ScoreVersionRepository(session=session).get_current_version(job_id)
            decisions = ReviewDecisionRepository(session=session).list_decisions(job_id)
            part_sheets = load_confirmed_part_sheets(session=session, job_id=job_id)
            resolutions = AiResolutionRepository(session=session).list_resolutions(job_id)
            labels = PieceLabelRepository(session=session).get_labels(job_id)
        return _ExportSource(
            job_id=job_id,
            upload_file_name=job.upload_file_name,
            musicxml_inputs=MusicXmlInputs(
                score=last_version.score,
                accepted_decisions=accepted_decisions_of(decisions),
                resolutions=resolutions,
                part_sheets=part_sheets,
            ),
            decisions=decisions,
            texts=labels.texts,
        )

    def _file_content(self, *, export_source: _ExportSource, export_format: ExportFormat) -> bytes:
        """Write the score in `export_format`; only the PDF marks corrected bars."""
        match export_format:
            case ExportFormat.MUSICXML:
                return self._musicxml_content(export_source)
            case ExportFormat.MIDI:
                score = _downloaded_score(export_source)
                return midi_from_score(score=score, settings=self._midi_settings)
            case ExportFormat.PDF:
                engraving_musicxml = musicxml_for_engraving_from_score(
                    _downloaded_score(export_source),
                    marked_element_ids=_marked_ids_of(export_source),
                )
                return pdf_from_musicxml(engraving_musicxml)
            case _:
                assert_never(export_format)

    def _musicxml_content(self, export_source: _ExportSource) -> bytes:
        """The review's file, unless the user renamed the piece: then it is written anew."""
        if renames_score(export_source.texts):
            return musicxml_from_score(_downloaded_score(export_source))
        return self._musicxml_cache.musicxml_of(
            job_id=export_source.job_id, inputs=export_source.musicxml_inputs
        )

    def _transposed_content(
        self, *, export_source: _ExportSource, export_format: ExportFormat, semitones: int
    ) -> bytes:
        """Write the moved score; it is not kept, so the cache of the review's file is not used."""
        score = _downloaded_score(export_source)
        moved_score = transposed_score(score=score, semitones=semitones)
        match export_format:
            case ExportFormat.MUSICXML:
                return musicxml_from_score(moved_score)
            case ExportFormat.MIDI:
                return midi_from_score(score=moved_score, settings=self._midi_settings)
            case ExportFormat.PDF:
                engraving_musicxml = musicxml_for_engraving_from_score(
                    moved_score, marked_element_ids=_marked_ids_of(export_source)
                )
                return pdf_from_musicxml(engraving_musicxml)
            case _:
                assert_never(export_format)


def _downloaded_score(export_source: _ExportSource) -> Score:
    """The score with every correction, under the user's title and composer."""
    score = corrected_score_with_words(export_source.musicxml_inputs)
    return score_with_texts(score=score, texts=export_source.texts)


def _marked_ids_of(export_source: _ExportSource) -> frozenset[ElementId]:
    """The notes and rests the PDF draws in colour."""
    inputs = export_source.musicxml_inputs
    corrections = apply_automatic_corrections(
        score=inputs.score,
        decisions=inputs.accepted_decisions,
        resolutions=inputs.resolutions,
    )
    return marked_element_ids(
        score=inputs.score, decisions=export_source.decisions, corrections=corrections
    )

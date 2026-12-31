"""The voice sheet use case of the API: list a job's voices and print their sheets."""

from collections.abc import Sequence
from dataclasses import dataclass
from http import HTTPStatus

from app.domain.jobs.export_files import voice_sheet_file_names
from app.domain.jobs.job import JobId
from app.domain.score.basics.element_id import ElementId
from app.domain.score.derived.instrument_part import can_be_written_for_another_instrument
from app.domain.score.model.score import Part, Score
from app.domain.shared.errors import ErrorCode, OpenScoreError
from app.services.export.export_service import ExportService
from app.services.export.voice_sheets import (
    VoiceSheetArchive,
    VoiceSheetOptions,
    VoiceSheetRequest,
    part_ids_of_preview,
    voice_sheet,
    voice_sheet_archive,
)


class UnknownPartError(OpenScoreError):
    """The score has no part with the asked-for id."""

    error_code = ErrorCode.NOT_FOUND
    http_status = HTTPStatus.NOT_FOUND


class UnsuitablePartError(OpenScoreError):
    """The part cannot be written for another instrument."""

    error_code = ErrorCode.INVALID_REQUEST
    http_status = HTTPStatus.UNPROCESSABLE_ENTITY


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetPdf:
    """One voice sheet as a file.

    Attributes:
        file_name: The name to save it under.
        content: The PDF's bytes.
    """

    file_name: str
    content: bytes


class VoiceSheetService:
    """Makes a job's voice sheets from the score as it is downloaded."""

    def __init__(self, *, export_service: ExportService) -> None:
        """Take the score of each job from `export_service`."""
        self._export_service = export_service

    def parts_of_job(self, job_id: JobId) -> tuple[Part, ...]:
        """Return the parts of the job's score, each of which can get a sheet.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job is not `ready_for_review`.
        """
        return self._export_service.score_of_job(job_id).score.parts

    def archive_of_job(self, *, job_id: JobId, request: VoiceSheetRequest) -> VoiceSheetArchive:
        """Make the asked-for sheets as one ZIP file.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job is not `ready_for_review`.
            UnknownPartError: If the score lacks one of the parts.
            UnsuitablePartError: If a part cannot be written for another instrument.
        """
        score_to_export = self._export_service.score_of_job(job_id)
        instrument_part_ids = [sheet.part_id for sheet in request.instrument_sheets]
        _require_parts(
            score=score_to_export.score, part_ids=(*request.part_ids, *instrument_part_ids)
        )
        _require_rewritable_parts(score=score_to_export.score, part_ids=instrument_part_ids)
        return voice_sheet_archive(
            score=score_to_export.score,
            request=request,
            upload_file_name=score_to_export.upload_file_name,
        )

    def sheet_of_part(
        self, *, job_id: JobId, part_id: ElementId, options: VoiceSheetOptions
    ) -> SheetPdf:
        """Make the sheet one part is on, to look at before downloading.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job is not `ready_for_review`.
            UnknownPartError: If the score lacks the part.
        """
        score_to_export = self._export_service.score_of_job(job_id)
        _require_parts(score=score_to_export.score, part_ids=(part_id,))
        score = score_to_export.score
        (part,) = (part for part in score.parts if part.element_id == part_id)
        sheet_part_ids = part_ids_of_preview(part=part, options=options)
        sheet = voice_sheet(score=score, part_ids=sheet_part_ids, options=options)
        (file_name,) = voice_sheet_file_names(
            upload_file_name=score_to_export.upload_file_name, voice_names=(sheet.voice_name,)
        )
        return SheetPdf(file_name=file_name, content=sheet.pdf)


def _require_parts(*, score: Score, part_ids: Sequence[ElementId]) -> None:
    known_ids = {part.element_id for part in score.parts}
    if known_ids.issuperset(part_ids):
        return
    raise UnknownPartError(message="The score has no such voice. Reload the page.")


def _require_rewritable_parts(*, score: Score, part_ids: Sequence[ElementId]) -> None:
    for part in score.parts:
        is_asked_for = part.element_id in part_ids
        if is_asked_for and not can_be_written_for_another_instrument(part):
            message = f"{part.name} cannot be written for another instrument."
            raise UnsuitablePartError(message=message)

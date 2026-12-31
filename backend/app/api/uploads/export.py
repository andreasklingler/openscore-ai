"""Export route: a job's score as a MusicXML, MIDI or PDF file to download."""

from collections.abc import Mapping
from http import HTTPStatus
from types import MappingProxyType
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel

from app.api.shared.media_types import MIDI_MEDIA_TYPE, MUSICXML_MEDIA_TYPE, PDF_MEDIA_TYPE
from app.domain.jobs.export_files import ExportFormat
from app.domain.jobs.job import JobId
from app.domain.score.derived.transposed_score import LARGEST_TRANSPOSITION
from app.services.export.export_service import ExportedFile, ExportService

EXPORT_PATH = "/api/v1/jobs/{job_id}/export/{export_format}"
TRANSPOSITION_PATH = "/api/v1/jobs/{job_id}/transposition"
MEDIA_TYPES: Mapping[ExportFormat, str] = MappingProxyType(
    {
        ExportFormat.MUSICXML: MUSICXML_MEDIA_TYPE,
        ExportFormat.MIDI: MIDI_MEDIA_TYPE,
        ExportFormat.PDF: PDF_MEDIA_TYPE,
    }
)


Semitones = Annotated[int, Query(ge=-LARGEST_TRANSPOSITION, le=LARGEST_TRANSPOSITION)]


class TranspositionResponse(BaseModel):
    """What moving the piece up or down would give.

    Attributes:
        key_before: Sharps (positive) or flats of the key the piece starts in.
        key_after: The same after the move.
        warnings: The voices that would leave their usual range, one sentence each.
    """

    key_before: int
    key_after: int
    warnings: list[str]


def download_response_from_exported_file(exported_file: ExportedFile) -> Response:
    """Answer with the file as a download, under its file name.

    The file name holds only ASCII letters, digits, `-`, `_` and the extension's dot, so it
    needs no quoting or encoding in the header.
    """
    content_disposition = f'attachment; filename="{exported_file.file_name}"'
    return Response(
        content=exported_file.content,
        media_type=MEDIA_TYPES[exported_file.export_format],
        headers={"Content-Disposition": content_disposition},
    )


def create_export_router(export_service: ExportService) -> APIRouter:
    """Build the export route around `export_service`.

    The route is a plain function, so FastAPI runs it in its thread pool: it reads the
    database, which blocks.
    """
    router = APIRouter(tags=["export"])

    def export_job(job_id: UUID, export_format: ExportFormat, semitones: Semitones = 0) -> Response:
        """Download the job's last score version as MusicXML, MIDI or PDF.

        Answers 409 `job_state_conflict` unless the job is `ready_for_review`.
        Open issues are exported as transcribed; downloading changes nothing. With `semitones`
        the piece is moved up or down in the file.
        """
        exported_file = export_service.export_job(
            job_id=JobId(job_id), export_format=export_format, semitones=semitones
        )
        return download_response_from_exported_file(exported_file)

    _add_transposition_route(router=router, export_service=export_service)
    router.add_api_route(
        path=EXPORT_PATH,
        endpoint=export_job,
        methods=["GET"],
        response_class=Response,
        responses={
            HTTPStatus.OK: {"content": {media_type: {} for media_type in MEDIA_TYPES.values()}}
        },
    )
    return router


def _add_transposition_route(*, router: APIRouter, export_service: ExportService) -> None:
    def show_transposition(job_id: UUID, semitones: Semitones) -> TranspositionResponse:
        """Say what moving the piece would give: the key and the voices that leave their range.

        Answers 409 `job_state_conflict` unless the job is `ready_for_review`.
        """
        preview = export_service.transposition_of_job(job_id=JobId(job_id), semitones=semitones)
        return TranspositionResponse(
            key_before=preview.key_before,
            key_after=preview.key_after,
            warnings=list(preview.warnings),
        )

    router.add_api_route(path=TRANSPOSITION_PATH, endpoint=show_transposition, methods=["GET"])

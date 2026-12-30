"""Voice sheet routes: a job's voices, and their sheets to look at or download."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel

from app.api.shared.media_types import PDF_MEDIA_TYPE, ZIP_MEDIA_TYPE
from app.api.uploads.export import Semitones
from app.domain.jobs.job import JobId
from app.domain.score.basics.element_id import ElementId
from app.domain.score.derived.instrument_part import (
    InstrumentChoice,
    can_be_written_for_another_instrument,
)
from app.domain.score.model.score import Part
from app.domain.shared.errors import ErrorCode, OpenScoreError
from app.services.export.voice_sheet_service import VoiceSheetService
from app.services.export.voice_sheets import (
    InstrumentSheet,
    VoiceSheetOptions,
    VoiceSheetRequest,
)

VOICES_PATH = "/api/v1/jobs/{job_id}/voices"
VOICE_SHEET_ARCHIVE_PATH = "/api/v1/jobs/{job_id}/voice-sheets"
VOICE_SHEET_PATH = "/api/v1/jobs/{job_id}/voice-sheets/{part_id}"


class VoiceResponse(BaseModel):
    """A part of the score that can get its own sheet.

    Attributes:
        part_id: The part's id.
        name: The voice's name.
        can_change_instrument: Whether the voice can be written for another instrument: it is on
            one staff and it is known how it sounds.
        shares_staff_with: The id of the voice written on the same staff, or null.
    """

    part_id: str
    name: str
    shares_staff_with: str | None
    can_change_instrument: bool


class IncompleteInstrumentSheetError(OpenScoreError):
    """Only one of the voice and the instrument of the extra sheet is named."""

    error_code = ErrorCode.INVALID_REQUEST
    http_status = HTTPStatus.UNPROCESSABLE_ENTITY


class VoiceSheetQuery(BaseModel):
    """How the sheets are printed, as query parameters. The defaults suit most singers."""

    combine_long_rests: bool = True
    turn_pages_at_rests: bool = True
    put_shared_staff_on_one_sheet: bool = False
    semitones: Semitones = 0
    instrument_part_id: str | None = None
    instrument: InstrumentChoice | None = None

    def options(self) -> VoiceSheetOptions:
        """The query as the service takes it."""
        return VoiceSheetOptions(
            combines_long_rests=self.combine_long_rests,
            turns_pages_at_rests=self.turn_pages_at_rests,
            puts_shared_staff_on_one_sheet=self.put_shared_staff_on_one_sheet,
            semitones=self.semitones,
        )

    def instrument_sheets(self) -> tuple[InstrumentSheet, ...]:
        """The extra sheet the query asks for, if it asks for one.

        Raises:
            IncompleteInstrumentSheetError: If it names a voice without an instrument or an
                instrument without a voice.
        """
        if self.instrument_part_id is None and self.instrument is None:
            return ()
        if self.instrument_part_id is None or self.instrument is None:
            message = "Choose both the voice and the instrument."
            raise IncompleteInstrumentSheetError(message=message)
        part_id = ElementId(self.instrument_part_id)
        return (InstrumentSheet(part_id=part_id, choice=self.instrument),)


def create_voice_sheet_router(voice_sheet_service: VoiceSheetService) -> APIRouter:
    """Build the voice sheet routes around `voice_sheet_service`.

    The routes are plain functions, so FastAPI runs them in its thread pool: they read the
    database and engrave, which block.
    """
    router = APIRouter(tags=["export"])
    _add_voice_list_route(router=router, voice_sheet_service=voice_sheet_service)
    _add_archive_route(router=router, voice_sheet_service=voice_sheet_service)
    _add_single_sheet_route(router=router, voice_sheet_service=voice_sheet_service)
    return router


def _add_voice_list_route(*, router: APIRouter, voice_sheet_service: VoiceSheetService) -> None:
    def list_voices(job_id: UUID) -> list[VoiceResponse]:
        """List the voices of the job's score, in score order.

        Answers 409 `job_state_conflict` unless the job is `ready_for_review`.
        """
        parts = voice_sheet_service.parts_of_job(JobId(job_id))
        return [_voice_response(part) for part in parts]

    router.add_api_route(path=VOICES_PATH, endpoint=list_voices, methods=["GET"])


def _add_archive_route(*, router: APIRouter, voice_sheet_service: VoiceSheetService) -> None:
    def download_voice_sheets(
        job_id: UUID,
        part_id: Annotated[list[str], Query(min_length=1)],
        query: Annotated[VoiceSheetQuery, Depends()],
    ) -> Response:
        """Download one PDF for each asked-for voice, together in a ZIP file.

        With `instrument_part_id` and `instrument`, that voice also gets a sheet written for the
        instrument.
        """
        # An id the score lacks is answered 404 by the service.
        request = VoiceSheetRequest(
            part_ids=tuple(ElementId(text) for text in part_id),
            options=query.options(),
            instrument_sheets=query.instrument_sheets(),
        )
        archive = voice_sheet_service.archive_of_job(job_id=JobId(job_id), request=request)
        content_disposition = f'attachment; filename="{archive.file_name}"'
        return Response(
            content=archive.content,
            media_type=ZIP_MEDIA_TYPE,
            headers={"Content-Disposition": content_disposition},
        )

    router.add_api_route(
        path=VOICE_SHEET_ARCHIVE_PATH,
        endpoint=download_voice_sheets,
        methods=["GET"],
        response_class=Response,
        responses={HTTPStatus.OK: {"content": {ZIP_MEDIA_TYPE: {}}}},
    )


def _add_single_sheet_route(*, router: APIRouter, voice_sheet_service: VoiceSheetService) -> None:
    def show_voice_sheet(
        job_id: UUID, part_id: str, query: Annotated[VoiceSheetQuery, Depends()]
    ) -> Response:
        """Show one voice's sheet in the browser."""
        sheet = voice_sheet_service.sheet_of_part(
            job_id=JobId(job_id), part_id=ElementId(part_id), options=query.options()
        )
        content_disposition = f'inline; filename="{sheet.file_name}"'
        return Response(
            content=sheet.content,
            media_type=PDF_MEDIA_TYPE,
            headers={"Content-Disposition": content_disposition},
        )

    router.add_api_route(
        path=VOICE_SHEET_PATH,
        endpoint=show_voice_sheet,
        methods=["GET"],
        response_class=Response,
        responses={HTTPStatus.OK: {"content": {PDF_MEDIA_TYPE: {}}}},
    )


def _voice_response(part: Part) -> VoiceResponse:
    return VoiceResponse(
        part_id=part.element_id,
        name=part.name,
        shares_staff_with=part.shares_staff_with,
        can_change_instrument=can_be_written_for_another_instrument(part),
    )

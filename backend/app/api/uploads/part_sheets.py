"""Part sheet routes: upload further scans for a job, list, match and remove them."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Response, UploadFile
from pydantic import BaseModel, ConfigDict

from app.api.shared.media_types import PNG_MEDIA_TYPE
from app.api.uploads.jobs import BYTES_READ_PAST_THE_LIMIT
from app.domain.jobs.job import JobFailureReason, JobId
from app.domain.jobs.part_sheet import PartSheet, PartSheetCheckState, PartSheetKey, PartSheetState
from app.domain.score.basics.element_id import ElementId
from app.services.part_sheets.part_sheet_service import (
    PartChoice,
    PartSheetOverview,
    PartSheetService,
    PartSheetUpload,
)

PART_SHEET_PAGE_IMAGE_PATH = (
    "/api/v1/jobs/{job_id}/part-sheets/{source_number}/pages/{page_number}/image"
)
PART_SHEETS_PATH = "/api/v1/jobs/{job_id}/part-sheets"
PART_SHEET_PATH = "/api/v1/jobs/{job_id}/part-sheets/{source_number}"
PART_CHOICE_PATH = "/api/v1/jobs/{job_id}/part-sheets/{source_number}/part"


class PartSheetResponse(BaseModel):
    """One part sheet of a job and how far reading it got."""

    model_config = ConfigDict(frozen=True)

    source_number: int
    upload_file_name: str
    state: PartSheetState
    failure_reason: JobFailureReason | None
    page_count: int | None
    matched_part_id: str | None
    """The part of the score the user said the sheet is."""
    check_state: PartSheetCheckState | None
    """Set while the AI still checks the sheet against the score."""
    is_in_score: bool
    """Whether the sheet's pages were added to the score."""
    suggested_part_id: str | None
    """The part the sheet most likely is, to confirm.

    Only the list suggests, and only for a sheet without a confirmed part.
    """


class ScorePartResponse(BaseModel):
    """A part of the score a part sheet can be matched to."""

    model_config = ConfigDict(frozen=True)

    part_id: str
    name: str


class PartSheetListResponse(BaseModel):
    """A job's part sheets in upload order, with the parts of its score."""

    model_config = ConfigDict(frozen=True)

    part_sheets: list[PartSheetResponse]
    score_parts: list[ScorePartResponse]


class PartChoiceRequest(BaseModel):
    """Which part of the score a sheet is; null takes the answer back."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    part_id: str | None


def part_sheet_response_from_part_sheet(
    part_sheet: PartSheet, *, suggested_part_id: str | None = None
) -> PartSheetResponse:
    """Describe a part sheet for the API."""
    return PartSheetResponse(
        source_number=part_sheet.source_number,
        upload_file_name=part_sheet.upload_file_name,
        state=part_sheet.state,
        failure_reason=part_sheet.failure_reason,
        page_count=part_sheet.page_count,
        matched_part_id=part_sheet.matched_part_id,
        check_state=part_sheet.check_state,
        is_in_score=part_sheet.merged_version is not None,
        suggested_part_id=suggested_part_id,
    )


def part_sheet_list_response_from_overview(overview: PartSheetOverview) -> PartSheetListResponse:
    """Describe a job's part sheets and score parts for the API."""
    return PartSheetListResponse(
        part_sheets=[
            part_sheet_response_from_part_sheet(
                suggested.part_sheet, suggested_part_id=suggested.suggested_part_id
            )
            for suggested in overview.sheets
        ],
        score_parts=[
            ScorePartResponse(part_id=part.part_id, name=part.name) for part in overview.score_parts
        ],
    )


def create_part_sheets_router(
    *, part_sheet_service: PartSheetService, max_upload_bytes: int
) -> APIRouter:
    """Build the part sheet routes around `part_sheet_service`.

    Plain functions, so FastAPI runs their blocking work in its thread pool.
    """
    router = APIRouter(tags=["part sheets"])

    def upload_part_sheet(job_id: UUID, file: Annotated[UploadFile, File()]) -> PartSheetResponse:
        """Upload one singer's or instrument's music to check the score against."""
        content = file.file.read(max_upload_bytes + BYTES_READ_PAST_THE_LIMIT)
        upload = PartSheetUpload(file_name=file.filename, content=content)
        part_sheet = part_sheet_service.add_part_sheet(job_id=JobId(job_id), upload=upload)
        return part_sheet_response_from_part_sheet(part_sheet)

    def list_part_sheets(job_id: UUID) -> PartSheetListResponse:
        """List a job's part sheets."""
        overview = part_sheet_service.overview(JobId(job_id))
        return part_sheet_list_response_from_overview(overview)

    def choose_part(
        job_id: UUID, source_number: int, request: PartChoiceRequest
    ) -> PartSheetResponse:
        """Confirm which part of the score a sheet is."""
        choice = PartChoice(
            key=PartSheetKey(job_id=JobId(job_id), source_number=source_number),
            part_id=None if request.part_id is None else ElementId(request.part_id),
        )
        return part_sheet_response_from_part_sheet(part_sheet_service.choose_part(choice))

    def get_page_image(job_id: UUID, source_number: int, page_number: int) -> Response:
        """Return one page image of a part sheet as PNG."""
        key = PartSheetKey(job_id=JobId(job_id), source_number=source_number)
        png_bytes = part_sheet_service.load_page_image(key=key, page_number=page_number)
        return Response(content=png_bytes, media_type=PNG_MEDIA_TYPE)

    def delete_part_sheet(job_id: UUID, source_number: int) -> None:
        """Remove a part sheet, its file and what was read from it."""
        key = PartSheetKey(job_id=JobId(job_id), source_number=source_number)
        part_sheet_service.delete_part_sheet(key)

    router.add_api_route(
        path=PART_SHEET_PAGE_IMAGE_PATH,
        endpoint=get_page_image,
        methods=["GET"],
        response_class=Response,
        responses={HTTPStatus.OK: {"content": {PNG_MEDIA_TYPE: {}}}},
    )
    router.add_api_route(
        path=PART_SHEETS_PATH,
        endpoint=upload_part_sheet,
        methods=["POST"],
        response_model=PartSheetResponse,
        status_code=HTTPStatus.CREATED,
    )
    router.add_api_route(
        path=PART_SHEETS_PATH,
        endpoint=list_part_sheets,
        methods=["GET"],
        response_model=PartSheetListResponse,
    )
    router.add_api_route(
        path=PART_CHOICE_PATH,
        endpoint=choose_part,
        methods=["PUT"],
        response_model=PartSheetResponse,
    )
    router.add_api_route(
        path=PART_SHEET_PATH,
        endpoint=delete_part_sheet,
        methods=["DELETE"],
        status_code=HTTPStatus.NO_CONTENT,
    )
    return router

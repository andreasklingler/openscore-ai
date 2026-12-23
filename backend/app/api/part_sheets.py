"""Part sheet routes: upload further PDFs for a job, list them and remove them."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, UploadFile
from pydantic import BaseModel, ConfigDict

from app.domain.jobs.job import JobFailureReason, JobId
from app.domain.jobs.part_sheet import PartSheet, PartSheetKey, PartSheetState
from app.services.part_sheet_service import PartSheetService, PartSheetUpload

PART_SHEETS_PATH = "/api/v1/jobs/{job_id}/part-sheets"
PART_SHEET_PATH = "/api/v1/jobs/{job_id}/part-sheets/{source_number}"
# One byte past the limit is enough to tell that a file is too large.
BYTES_READ_PAST_THE_LIMIT = 1


class PartSheetResponse(BaseModel):
    """One part sheet of a job and how far reading it got."""

    model_config = ConfigDict(frozen=True)

    source_number: int
    upload_file_name: str
    state: PartSheetState
    failure_reason: JobFailureReason | None
    page_count: int | None


class PartSheetListResponse(BaseModel):
    """A job's part sheets in upload order."""

    model_config = ConfigDict(frozen=True)

    part_sheets: list[PartSheetResponse]


def part_sheet_response_from_part_sheet(part_sheet: PartSheet) -> PartSheetResponse:
    """Describe a part sheet for the API."""
    return PartSheetResponse(
        source_number=part_sheet.source_number,
        upload_file_name=part_sheet.upload_file_name,
        state=part_sheet.state,
        failure_reason=part_sheet.failure_reason,
        page_count=part_sheet.page_count,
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
        part_sheets = part_sheet_service.list_part_sheets(JobId(job_id))
        responses = [part_sheet_response_from_part_sheet(sheet) for sheet in part_sheets]
        return PartSheetListResponse(part_sheets=responses)

    def delete_part_sheet(job_id: UUID, source_number: int) -> None:
        """Remove a part sheet, its file and what was read from it."""
        key = PartSheetKey(job_id=JobId(job_id), source_number=source_number)
        part_sheet_service.delete_part_sheet(key)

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
        path=PART_SHEET_PATH,
        endpoint=delete_part_sheet,
        methods=["DELETE"],
        status_code=HTTPStatus.NO_CONTENT,
    )
    return router

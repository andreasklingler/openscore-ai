"""Job routes: upload a PDF, list jobs, read one job with its page statuses, delete a job."""

from collections.abc import Mapping
from datetime import datetime
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, UploadFile
from pydantic import BaseModel, ConfigDict

from app.core.config import AppSettings, ModelPrice
from app.domain.jobs.ai_usage import JobAiUsage
from app.domain.jobs.job import (
    JobFailureReason,
    JobId,
    JobPage,
    JobState,
    PageFailureReason,
    PageStatus,
)
from app.services.jobs.job_ai_usage import job_ai_usage
from app.services.jobs.job_service import JobService, JobWithPages, PdfUpload

JOBS_PATH = "/api/v1/jobs"
JOB_PATH = "/api/v1/jobs/{job_id}"
# One byte past the limit is enough to tell that a file is too large.
BYTES_READ_PAST_THE_LIMIT = 1


class PageResponse(BaseModel):
    """How far one page of a job got."""

    model_config = ConfigDict(frozen=True)

    page_number: int
    status: PageStatus
    failure_reason: PageFailureReason | None


class AiUsageResponse(BaseModel):
    """What the job's AI calls used so far. `cost_usd` is null when a model has no price."""

    model_config = ConfigDict(frozen=True)

    input_tokens: int
    output_tokens: int
    cost_usd: float | None


class JobResponse(BaseModel):
    """A job: its state, why it failed (if it did) and the status of each page."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    upload_file_name: str
    state: JobState
    failure_reason: JobFailureReason | None
    page_count: int | None
    created_at: datetime
    updated_at: datetime
    pages: list[PageResponse]
    ai_usage: AiUsageResponse | None
    has_reading_choice: bool
    scan_count: int
    coloured_note_count: int | None
    last_changed_at: datetime


class JobListResponse(BaseModel):
    """All jobs, newest first."""

    model_config = ConfigDict(frozen=True)

    jobs: list[JobResponse]


def page_response_from_job_page(job_page: JobPage) -> PageResponse:
    """Describe a page for the API."""
    return PageResponse(
        page_number=job_page.page_number,
        status=job_page.status,
        failure_reason=job_page.failure_reason,
    )


def ai_usage_response(usage: JobAiUsage | None) -> AiUsageResponse | None:
    """Describe a job's AI usage for the API; None when it was not recorded."""
    if usage is None:
        return None
    return AiUsageResponse(
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cost_usd=usage.cost_usd,
    )


def _last_changed_at(job_with_pages: JobWithPages) -> datetime:
    """The later of the score's last save and the job's own last change, such as a keep."""
    updated_at = job_with_pages.job.updated_at
    if job_with_pages.score_saved_at is None:
        return updated_at
    return max(updated_at, job_with_pages.score_saved_at)


def job_response_from_job_with_pages(
    *, job_with_pages: JobWithPages, model_prices: Mapping[str, ModelPrice]
) -> JobResponse:
    """Describe a job, its pages and its AI usage for the API."""
    job = job_with_pages.job
    page_responses = [page_response_from_job_page(page) for page in job_with_pages.pages]
    return JobResponse(
        id=job.id,
        upload_file_name=job.upload_file_name,
        state=job.state,
        failure_reason=job.failure_reason,
        page_count=job.page_count,
        created_at=job.created_at,
        updated_at=job.updated_at,
        pages=page_responses,
        has_reading_choice=job_with_pages.has_reading_choice,
        scan_count=job_with_pages.scan_count,
        coloured_note_count=job.coloured_note_count,
        last_changed_at=_last_changed_at(job_with_pages),
        ai_usage=ai_usage_response(
            job_ai_usage(job_with_pages=job_with_pages, model_prices=model_prices)
        ),
    )


def create_jobs_router(*, job_service: JobService, settings: AppSettings) -> APIRouter:
    """Build the job routes around `job_service`.

    The routes are plain functions, so FastAPI runs them in its thread pool: the job service
    reads files, renders with PDFium and uses the database, which all block.

    Args:
        job_service: Does the work behind every route.
        settings: The upload limit, past which the route reads at most one byte more, and the
            model prices for the AI cost.
    """
    router = APIRouter(tags=["jobs"])
    max_upload_bytes = settings.max_upload_bytes
    model_prices = settings.llm_model_prices

    def upload_job(
        file: Annotated[UploadFile, File()],
        *,
        check_parts_first: Annotated[bool, Form()] = False,
        read_overnight: Annotated[bool, Form()] = False,
    ) -> JobResponse:
        """Upload a PDF and create a job for it. The worker starts on it within seconds.

        Reading stops one byte past the limit, which bounds memory. Starlette has already
        spooled the whole upload to a temporary file by then, so the server or proxy in front
        must limit the request body size to bound disk use.

        With `check_parts_first`, reading waits until the user confirms what the first look
        at the sheet found. With `read_overnight`, the reading is delayed and cheaper; it
        always waits for that confirmation first. Ignored while overnight reading is off.
        """
        content = file.file.read(max_upload_bytes + BYTES_READ_PAST_THE_LIMIT)
        upload = PdfUpload(
            file_name=file.filename,
            content=content,
            check_parts_first=check_parts_first,
            read_overnight=read_overnight,
        )
        job_with_pages = job_service.create_job_from_upload(upload)
        return job_response_from_job_with_pages(
            job_with_pages=job_with_pages, model_prices=model_prices
        )

    def list_jobs() -> JobListResponse:
        """List every job with the status of its pages, newest first."""
        jobs_with_pages = job_service.list_jobs_with_pages_newest_first()
        job_responses = [
            job_response_from_job_with_pages(job_with_pages=job, model_prices=model_prices)
            for job in jobs_with_pages
        ]
        return JobListResponse(jobs=job_responses)

    def get_job(job_id: UUID) -> JobResponse:
        """Read one job: its state, failure reason and the status of each page."""
        job_with_pages = job_service.get_job_with_pages(JobId(job_id))
        return job_response_from_job_with_pages(
            job_with_pages=job_with_pages, model_prices=model_prices
        )

    def delete_job(job_id: UUID) -> None:
        """Delete a job with its score, review and files; stored AI results are kept."""
        job_service.delete_job(JobId(job_id))

    router.add_api_route(
        path=JOB_PATH,
        endpoint=delete_job,
        methods=["DELETE"],
        status_code=HTTPStatus.NO_CONTENT,
    )
    router.add_api_route(
        path=JOBS_PATH,
        endpoint=upload_job,
        methods=["POST"],
        response_model=JobResponse,
        status_code=HTTPStatus.CREATED,
    )
    router.add_api_route(
        path=JOBS_PATH, endpoint=list_jobs, methods=["GET"], response_model=JobListResponse
    )
    router.add_api_route(
        path=JOB_PATH, endpoint=get_job, methods=["GET"], response_model=JobResponse
    )
    return router

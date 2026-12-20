"""Job routes: upload a PDF, list jobs, read one job with the status of its pages."""

from datetime import datetime
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, UploadFile
from pydantic import BaseModel, ConfigDict

from app.domain.jobs import (
    JobFailureReason,
    JobId,
    JobPage,
    JobState,
    PageFailureReason,
    PageStatus,
)
from app.services.job_service import JobService, JobWithPages, PdfUpload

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


def job_response_from_job_with_pages(job_with_pages: JobWithPages) -> JobResponse:
    """Describe a job and its pages for the API."""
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
    )


def create_jobs_router(*, job_service: JobService, max_upload_bytes: int) -> APIRouter:
    """Build the job routes around `job_service`.

    The routes are plain functions, so FastAPI runs them in its thread pool: the job service
    reads files, renders with PDFium and uses the database, which all block.

    Args:
        job_service: Does the work behind every route.
        max_upload_bytes: The upload limit; the route reads at most one byte more.
    """
    router = APIRouter(tags=["jobs"])

    def upload_job(file: Annotated[UploadFile, File()]) -> JobResponse:
        """Upload a PDF and create a job for it. The worker starts on it within seconds.

        Reading stops one byte past the limit, which bounds memory. Starlette has already
        spooled the whole upload to a temporary file by then, so the server or proxy in front
        must limit the request body size to bound disk use.
        """
        content = file.file.read(max_upload_bytes + BYTES_READ_PAST_THE_LIMIT)
        upload = PdfUpload(file_name=file.filename, content=content)
        job_with_pages = job_service.create_job_from_upload(upload)
        return job_response_from_job_with_pages(job_with_pages)

    def list_jobs() -> JobListResponse:
        """List every job with the status of its pages, newest first."""
        jobs_with_pages = job_service.list_jobs_with_pages_newest_first()
        job_responses = [job_response_from_job_with_pages(job) for job in jobs_with_pages]
        return JobListResponse(jobs=job_responses)

    def get_job(job_id: UUID) -> JobResponse:
        """Read one job: its state, failure reason and the status of each page."""
        job_with_pages = job_service.get_job_with_pages(JobId(job_id))
        return job_response_from_job_with_pages(job_with_pages)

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

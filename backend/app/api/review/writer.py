"""The routes of whose handwriting a piece is in."""

from http import HTTPStatus
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.domain.jobs.job import JobId
from app.domain.jobs.writer import WRITER_NAME_MAX_LENGTH, JobWriter
from app.services.review.writer_habits import WriterService

WRITER_PATH = "/api/v1/jobs/{job_id}/writer"


class WriterResponse(BaseModel):
    """A job's writer and what is known about writers."""

    model_config = ConfigDict(frozen=True)

    writer: str | None
    checks_habits: bool
    known_writers: list[str]
    habits: list[str]
    """The writer's habits in the other pieces, one sentence each."""


class WriterRequest(BaseModel):
    """Say whose handwriting a piece is in."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    writer: str | None = Field(max_length=WRITER_NAME_MAX_LENGTH)
    """A blank name is stored as no writer."""
    checks_habits: bool


def create_writer_router(*, writer_service: WriterService) -> APIRouter:
    """Build the routes. They are plain functions, so FastAPI runs them in its thread pool."""
    router = APIRouter(tags=["review"])

    def get_writer(job_id: UUID) -> WriterResponse:
        """The job's writer, the names used so far and the writer's habits."""
        overview = writer_service.overview(JobId(job_id))
        return WriterResponse(
            writer=overview.writer.name,
            checks_habits=overview.writer.checks_habits,
            known_writers=list(overview.known_names),
            habits=list(overview.habits),
        )

    def set_writer(job_id: UUID, writer_request: WriterRequest) -> None:
        """Save the job's writer."""
        name = (writer_request.writer or "").strip()
        writer = JobWriter(name=name or None, checks_habits=writer_request.checks_habits)
        writer_service.set_writer(job_id=JobId(job_id), writer=writer)

    router.add_api_route(
        path=WRITER_PATH, endpoint=get_writer, methods=["GET"], response_model=WriterResponse
    )
    router.add_api_route(
        path=WRITER_PATH,
        endpoint=set_writer,
        methods=["PUT"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )
    return router

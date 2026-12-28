"""The route that takes back the user's last change of a note."""

from typing import Literal, assert_never
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.api.notes import ReadingModel, StrictModel, reading_model
from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION, ScoreVersion
from app.domain.review.corrections.correction_undo import (
    UndoneInsertion,
    UndoneNote,
    UndoneRemoval,
    UndoneReplacement,
)
from app.services.review.note_corrections import NoteCorrectionService, UndoRequest


class UndoCorrectionRequest(StrictModel):
    """Undo the user's last correction."""

    score_version: int = Field(
        ge=FIRST_SCORE_VERSION, description="The score version the user was looking at."
    )


class UndoneReplacementResponse(BaseModel):
    """A changed note that is as before, to redo the change from."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["replaced"] = "replaced"
    element_id: str
    undone: ReadingModel
    restored: ReadingModel


class UndoneRemovalResponse(BaseModel):
    """A removed note that is back."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["removed"] = "removed"
    element_id: str
    restored: ReadingModel


class UndoneInsertionResponse(BaseModel):
    """An added note that is gone again; `element_id` is the note it followed."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["inserted"] = "inserted"
    element_id: str
    restored: ReadingModel
    content: ReadingModel


UndoneNoteResponse = UndoneReplacementResponse | UndoneRemovalResponse | UndoneInsertionResponse


def create_note_undo_router(note_correction_service: NoteCorrectionService) -> APIRouter:
    """Build the route around `note_correction_service`.

    The route is a plain function, so FastAPI runs it in its thread pool: it writes the
    database, which blocks.
    """
    router = APIRouter(tags=["review"])

    def undo_correction(job_id: UUID, undo_request: UndoCorrectionRequest) -> UndoneNoteResponse:
        """Take back the user's last correction, while the job is `ready_for_review`.

        Answers 409 `score_version_conflict` for an old version and 422 if there is nothing
        that can be undone.
        """
        undone = note_correction_service.undo_last(
            UndoRequest(
                job_id=JobId(job_id),
                seen_score_version=ScoreVersion(undo_request.score_version),
            )
        )
        return _undone_response(undone)

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/note-corrections/undo",
        endpoint=undo_correction,
        methods=["POST"],
        response_model=UndoneNoteResponse,
    )
    return router


def _undone_response(undone: UndoneNote) -> UndoneNoteResponse:
    match undone:
        case UndoneReplacement():
            return UndoneReplacementResponse(
                element_id=undone.element_id,
                undone=reading_model(undone.undone),
                restored=reading_model(undone.restored),
            )
        case UndoneRemoval():
            return UndoneRemovalResponse(
                element_id=undone.element_id, restored=reading_model(undone.restored)
            )
        case UndoneInsertion():
            return UndoneInsertionResponse(
                element_id=undone.element_id,
                restored=reading_model(undone.restored),
                content=reading_model(undone.content),
            )
        case _:
            assert_never(undone)

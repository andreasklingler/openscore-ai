"""The route of the score's history."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from app.api.review.notes import ReadingModel, reading_model
from app.domain.history.bar_changes import BarChange, NoteText
from app.domain.history.entries import Author, HistoryEntry
from app.domain.jobs.job import JobId
from app.services.review.score_history import ScoreHistoryService


class NoteTextResponse(BaseModel):
    """What one note or rest says, with its syllable."""

    model_config = ConfigDict(frozen=True)

    reading: ReadingModel
    syllable: str


class BarChangeResponse(BaseModel):
    """What one bar of one voice said before and after."""

    model_config = ConfigDict(frozen=True)

    part_name: str
    bar_name: str
    voice_number: int
    before: list[NoteTextResponse]
    after: list[NoteTextResponse]


class HistoryEntryResponse(BaseModel):
    """One saved change of the score."""

    model_config = ConfigDict(frozen=True)

    version: int
    made_at: datetime
    author: Author
    changes: list[BarChangeResponse]


class HistoryResponse(BaseModel):
    """The latest changes of a score, newest first."""

    model_config = ConfigDict(frozen=True)

    entries: list[HistoryEntryResponse]


def create_history_router(score_history_service: ScoreHistoryService) -> APIRouter:
    """Build the route around `score_history_service`.

    The route is a plain function, so FastAPI runs it in its thread pool: reading many score
    versions takes a while.
    """
    router = APIRouter(tags=["review"])

    def get_history(job_id: UUID) -> HistoryResponse:
        """The latest changes of the job's score."""
        entries = score_history_service.latest_entries(JobId(job_id))
        return HistoryResponse(entries=list(map(_entry_response, entries)))

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/history",
        endpoint=get_history,
        methods=["GET"],
        response_model=HistoryResponse,
    )
    return router


def _entry_response(entry: HistoryEntry) -> HistoryEntryResponse:
    return HistoryEntryResponse(
        version=entry.version,
        made_at=entry.made_at,
        author=entry.author,
        changes=list(map(_change_response, entry.changes)),
    )


def _change_response(change: BarChange) -> BarChangeResponse:
    return BarChangeResponse(
        part_name=change.place.part_name,
        bar_name=change.place.bar_name,
        voice_number=change.place.voice_number,
        before=list(map(_note_response, change.before)),
        after=list(map(_note_response, change.after)),
    )


def _note_response(note: NoteText) -> NoteTextResponse:
    return NoteTextResponse(reading=reading_model(note.reading), syllable=note.syllable)

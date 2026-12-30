"""The routes of the score's history."""

from datetime import datetime
from http import HTTPStatus
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.api.review.reading_models import ReadingModel, reading_model
from app.domain.history.bar_changes import BarChange
from app.domain.history.entries import Author, HistoryEntry
from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import ScoreVersion
from app.domain.review.corrections.user.put_back import SubmittedPutBack
from app.domain.score.basics.element_id import VoiceId
from app.domain.score.marks.articulation import Articulation
from app.domain.score.model.note_texts import NoteText
from app.services.review.note_corrections import NoteCorrectionService
from app.services.review.score_history import ScoreHistoryService

FIRST_CHANGED_VERSION = 2
"""The first version has nothing before it."""


class NoteTextResponse(BaseModel):
    """What one note or rest says, with its syllable and articulations."""

    model_config = ConfigDict(frozen=True)

    reading: ReadingModel
    syllable: str
    further_syllables: list[str]
    articulations: list[Articulation]


class BarChangeResponse(BaseModel):
    """What one bar of one voice said before and after."""

    model_config = ConfigDict(frozen=True)

    voice_id: str
    part_name: str
    bar_name: str
    voice_number: int
    before: list[NoteTextResponse]
    after: list[NoteTextResponse]


class HistoryEntryResponse(BaseModel):
    """One change of the score."""

    model_config = ConfigDict(frozen=True)

    version: int
    made_at: datetime | None
    """None for what the app changes while showing the score."""
    author: Author
    changes: list[BarChangeResponse]


class HistoryResponse(BaseModel):
    """The latest changes of a score, newest first."""

    model_config = ConfigDict(frozen=True)

    entries: list[HistoryEntryResponse]


class PutBackRequest(BaseModel):
    """Put one bar of one voice back to what it was before a change."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    voice_id: str
    changed_in_version: int = Field(ge=FIRST_CHANGED_VERSION)
    score_version: int = Field(ge=1)
    """The version the user saw."""


def create_history_router(
    *, score_history_service: ScoreHistoryService, note_correction_service: NoteCorrectionService
) -> APIRouter:
    """Build the routes of the history.

    The routes are plain functions, so FastAPI runs them in its thread pool: reading and
    writing score versions takes a while.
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
    _add_put_back_route(router=router, note_correction_service=note_correction_service)
    return router


def _add_put_back_route(
    *, router: APIRouter, note_correction_service: NoteCorrectionService
) -> None:
    def put_back(job_id: UUID, put_back_request: PutBackRequest) -> None:
        """Put a bar back as the next score version, while the job is `ready_for_review`.

        Answers 409 `score_version_conflict` for an old version and 422 if the bar cannot be
        put back or reads like that already.
        """
        note_correction_service.put_back(
            SubmittedPutBack(
                job_id=JobId(job_id),
                voice_id=VoiceId(put_back_request.voice_id),
                changed_in_version=ScoreVersion(put_back_request.changed_in_version),
                seen_score_version=ScoreVersion(put_back_request.score_version),
            )
        )

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/history/put-back",
        endpoint=put_back,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )


def _entry_response(entry: HistoryEntry) -> HistoryEntryResponse:
    return HistoryEntryResponse(
        version=entry.version,
        made_at=entry.made_at,
        author=entry.author,
        changes=list(map(bar_change_response, entry.changes)),
    )


def bar_change_response(change: BarChange) -> BarChangeResponse:
    """The change as the API writes it."""
    return BarChangeResponse(
        voice_id=change.place.voice_id,
        part_name=change.place.part_name,
        bar_name=change.place.bar_name,
        voice_number=change.place.voice_number,
        before=list(map(_note_response, change.before)),
        after=list(map(_note_response, change.after)),
    )


def _note_response(note: NoteText) -> NoteTextResponse:
    return NoteTextResponse(
        reading=reading_model(note.reading),
        syllable=note.syllable,
        further_syllables=list(note.further_syllables),
        articulations=list(note.articulations),
    )

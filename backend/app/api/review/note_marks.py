"""The routes for undo, mistakes of the sheet, syllables and articulations."""

from http import HTTPStatus
from typing import Literal, assert_never
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.review.notes import (
    NoteRequest,
    ReadingModel,
    StrictModel,
    reading_model,
    reading_of_model,
)
from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION, ScoreVersion
from app.domain.review.corrections.annotation_changes import ArticulationChange
from app.domain.review.corrections.correction_undo import (
    UndoneArticulations,
    UndoneChange,
    UndoneInsertion,
    UndoneMark,
    UndonePutBack,
    UndoneRemoval,
    UndoneReplacement,
    UndoneSyllable,
)
from app.domain.review.corrections.user_correction import (
    SheetMistake,
    SubmittedCorrection,
    SyllableChange,
)
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.lyrics import FIRST_VERSE_NUMBER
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


class UndoneMarkResponse(BaseModel):
    """A mistake of the sheet that is no longer marked."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["marked"] = "marked"
    element_id: str
    restored: ReadingModel


class SheetMistakesResponse(BaseModel):
    """The notes and rests marked as wrong on the sheet itself."""

    model_config = ConfigDict(frozen=True)

    element_ids: list[str]


class UndoneSyllableResponse(BaseModel):
    """A syllable that is as before, to redo the change from."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["syllable"] = "syllable"
    element_id: str
    restored: ReadingModel
    verse_number: int
    undone_syllable: str
    restored_syllable: str


class UndoneArticulationsResponse(BaseModel):
    """Articulations that are as before, to redo the change from."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["articulations"] = "articulations"
    element_id: str
    restored: ReadingModel
    undone_articulations: list[Articulation]
    restored_articulations: list[Articulation]


class UndonePutBackResponse(BaseModel):
    """A put back bar that is as before; there is nothing to redo it from."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["put_back"] = "put_back"
    element_id: str
    """The measure."""


MAXIMUM_SYLLABLE_LENGTH = 50
MAXIMUM_VERSE_NUMBER = 20


class SyllableRequest(NoteRequest):
    """Set the syllable of a note in one verse, written with its hyphens."""

    verse_number: int = Field(
        default=FIRST_VERSE_NUMBER, ge=FIRST_VERSE_NUMBER, le=MAXIMUM_VERSE_NUMBER
    )
    expected_syllable: str
    syllable: str = Field(max_length=MAXIMUM_SYLLABLE_LENGTH)


class ArticulationRequest(NoteRequest):
    """Set the articulations of a note; of a rest, only a fermata."""

    expected_articulations: list[Articulation]
    articulations: list[Articulation]

    @field_validator("articulations")
    @classmethod
    def each_mark_once(cls, articulations: list[Articulation]) -> list[Articulation]:
        """Refuse a mark listed twice, as part of request validation."""
        if len(set(articulations)) != len(articulations):
            message = "each articulation may be listed once"
            raise ValueError(message)
        return articulations


UndoneNoteResponse = (
    UndoneReplacementResponse
    | UndoneRemovalResponse
    | UndoneInsertionResponse
    | UndoneMarkResponse
    | UndoneSyllableResponse
    | UndoneArticulationsResponse
    | UndonePutBackResponse
)


def create_note_marks_router(note_correction_service: NoteCorrectionService) -> APIRouter:
    """Build the routes around `note_correction_service`.

    The routes are plain functions, so FastAPI runs them in its thread pool: it writes the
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
    _add_sheet_mistake_routes(router=router, note_correction_service=note_correction_service)
    _add_syllable_route(router=router, note_correction_service=note_correction_service)
    _add_articulation_route(router=router, note_correction_service=note_correction_service)
    return router


def _add_syllable_route(
    *, router: APIRouter, note_correction_service: NoteCorrectionService
) -> None:
    def set_syllable(job_id: UUID, syllable_request: SyllableRequest) -> None:
        """Change the syllable of a note, as the next score version."""
        change = SyllableChange(
            element_id=element_id_from_text(syllable_request.element_id),
            expected=reading_of_model(syllable_request.expected),
            verse_number=syllable_request.verse_number,
            expected_syllable=syllable_request.expected_syllable,
            syllable=syllable_request.syllable,
        )
        note_correction_service.correct(
            SubmittedCorrection(
                job_id=JobId(job_id),
                correction=change,
                seen_score_version=ScoreVersion(syllable_request.score_version),
            )
        )

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/note-syllables",
        endpoint=set_syllable,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )


def _add_articulation_route(
    *, router: APIRouter, note_correction_service: NoteCorrectionService
) -> None:
    def set_articulations(job_id: UUID, articulation_request: ArticulationRequest) -> None:
        """Change the articulations of a note or rest, as the next score version."""
        change = ArticulationChange(
            element_id=element_id_from_text(articulation_request.element_id),
            expected=reading_of_model(articulation_request.expected),
            expected_articulations=tuple(articulation_request.expected_articulations),
            articulations=tuple(articulation_request.articulations),
        )
        note_correction_service.correct(
            SubmittedCorrection(
                job_id=JobId(job_id),
                correction=change,
                seen_score_version=ScoreVersion(articulation_request.score_version),
            )
        )

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/note-articulations",
        endpoint=set_articulations,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )


def _add_sheet_mistake_routes(
    *, router: APIRouter, note_correction_service: NoteCorrectionService
) -> None:
    def mark_sheet_mistake(job_id: UUID, mistake_request: NoteRequest) -> None:
        """Mark a note as wrong on the sheet, as the next score version."""
        mistake = SheetMistake(
            element_id=element_id_from_text(mistake_request.element_id),
            expected=reading_of_model(mistake_request.expected),
        )
        note_correction_service.correct(
            SubmittedCorrection(
                job_id=JobId(job_id),
                correction=mistake,
                seen_score_version=ScoreVersion(mistake_request.score_version),
            )
        )

    def get_sheet_mistakes(job_id: UUID) -> SheetMistakesResponse:
        """The notes and rests marked as wrong on the sheet."""
        element_ids = note_correction_service.sheet_mistake_ids(JobId(job_id))
        return SheetMistakesResponse(element_ids=sorted(element_ids))

    path = "/api/v1/jobs/{job_id}/sheet-mistakes"
    router.add_api_route(
        path=path,
        endpoint=mark_sheet_mistake,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )
    router.add_api_route(
        path=path,
        endpoint=get_sheet_mistakes,
        methods=["GET"],
        response_model=SheetMistakesResponse,
    )


def _undone_response(undone: UndoneChange) -> UndoneNoteResponse:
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
        case UndonePutBack():
            return UndonePutBackResponse(element_id=undone.element_id)
        case UndoneSyllable():
            return UndoneSyllableResponse(
                element_id=undone.element_id,
                restored=reading_model(undone.restored),
                verse_number=undone.verse_number,
                undone_syllable=undone.undone_syllable,
                restored_syllable=undone.restored_syllable,
            )
        case UndoneArticulations():
            return UndoneArticulationsResponse(
                element_id=undone.element_id,
                restored=reading_model(undone.restored),
                undone_articulations=list(undone.undone_articulations),
                restored_articulations=list(undone.restored_articulations),
            )
        case UndoneMark():
            return UndoneMarkResponse(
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

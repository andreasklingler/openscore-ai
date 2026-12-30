"""The routes for undo, mistakes of the sheet and the signs under, over and beside notes."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.api.review.notes import NoteRequest
from app.api.review.reading_models import (
    RepeatMarksModel,
    StrictModel,
    reading_of_model,
    repeat_marks_of_model,
)
from app.api.review.undone_notes import UndoneNoteResponse, undone_response
from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION, ScoreVersion
from app.domain.review.corrections.user.annotation_changes import (
    ArticulationChange,
    DynamicChange,
    RepeatChange,
    SpannerChange,
    WordsChange,
)
from app.domain.review.corrections.user.user_correction import (
    SheetMistake,
    SubmittedCorrection,
    SyllableChange,
)
from app.domain.score.basics.element_id import ElementId, element_id_from_text
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.directions import Dynamic
from app.domain.score.marks.lyrics import FIRST_VERSE_NUMBER
from app.domain.score.marks.spanners import SpannerKind
from app.services.review.note_corrections import NoteCorrectionService, UndoRequest


class UndoCorrectionRequest(StrictModel):
    """Undo the user's last correction."""

    score_version: int = Field(
        ge=FIRST_SCORE_VERSION, description="The score version the user was looking at."
    )


class SheetMistakesResponse(BaseModel):
    """The notes and rests marked as wrong on the sheet itself."""

    model_config = ConfigDict(frozen=True)

    element_ids: list[str]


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


class SpannerRequest(NoteRequest):
    """Set where the slur or hairpin that starts at a note or rest ends; null removes it."""

    spanner_kind: SpannerKind
    expected_end_element_id: str | None
    end_element_id: str | None


class DynamicRequest(NoteRequest):
    """Set the dynamic where a note or rest stands."""

    expected_dynamic: Dynamic | None
    dynamic: Dynamic | None


MAXIMUM_WORDS_LENGTH = 100


class WordsRequest(NoteRequest):
    """Set the tempo or other words where a note or rest stands."""

    expected_words: str
    words: Annotated[str, StringConstraints(strip_whitespace=True, max_length=MAXIMUM_WORDS_LENGTH)]
    """Empty removes them."""


class RepeatRequest(NoteRequest):
    """Set the repeat signs and ending of the bar a note or rest stands in."""

    expected_repeat_marks: RepeatMarksModel
    repeat_marks: RepeatMarksModel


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
        return undone_response(undone)

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/note-corrections/undo",
        endpoint=undo_correction,
        methods=["POST"],
        response_model=UndoneNoteResponse,
    )
    _add_sheet_mistake_routes(router=router, note_correction_service=note_correction_service)
    _add_syllable_route(router=router, note_correction_service=note_correction_service)
    _add_articulation_route(router=router, note_correction_service=note_correction_service)
    _add_dynamic_route(router=router, note_correction_service=note_correction_service)
    _add_words_route(router=router, note_correction_service=note_correction_service)
    _add_repeat_route(router=router, note_correction_service=note_correction_service)
    _add_spanner_route(router=router, note_correction_service=note_correction_service)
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


def _add_dynamic_route(
    *, router: APIRouter, note_correction_service: NoteCorrectionService
) -> None:
    def set_dynamic(job_id: UUID, dynamic_request: DynamicRequest) -> None:
        """Change the dynamic at a note or rest, as the next score version."""
        change = DynamicChange(
            element_id=element_id_from_text(dynamic_request.element_id),
            expected=reading_of_model(dynamic_request.expected),
            expected_dynamic=dynamic_request.expected_dynamic,
            dynamic=dynamic_request.dynamic,
        )
        note_correction_service.correct(
            SubmittedCorrection(
                job_id=JobId(job_id),
                correction=change,
                seen_score_version=ScoreVersion(dynamic_request.score_version),
            )
        )

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/note-dynamics",
        endpoint=set_dynamic,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )


def _add_words_route(*, router: APIRouter, note_correction_service: NoteCorrectionService) -> None:
    def set_words(job_id: UUID, words_request: WordsRequest) -> None:
        """Change the tempo or other words at a note or rest, as the next score version."""
        change = WordsChange(
            element_id=element_id_from_text(words_request.element_id),
            expected=reading_of_model(words_request.expected),
            expected_words=words_request.expected_words,
            words=words_request.words,
        )
        note_correction_service.correct(
            SubmittedCorrection(
                job_id=JobId(job_id),
                correction=change,
                seen_score_version=ScoreVersion(words_request.score_version),
            )
        )

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/note-words",
        endpoint=set_words,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )


def _add_repeat_route(*, router: APIRouter, note_correction_service: NoteCorrectionService) -> None:
    def set_repeat_signs(job_id: UUID, repeat_request: RepeatRequest) -> None:
        """Change the repeat signs of a note's bar in every part, as the next score version."""
        change = RepeatChange(
            element_id=element_id_from_text(repeat_request.element_id),
            expected=reading_of_model(repeat_request.expected),
            expected_repeat_marks=repeat_marks_of_model(repeat_request.expected_repeat_marks),
            repeat_marks=repeat_marks_of_model(repeat_request.repeat_marks),
        )
        note_correction_service.correct(
            SubmittedCorrection(
                job_id=JobId(job_id),
                correction=change,
                seen_score_version=ScoreVersion(repeat_request.score_version),
            )
        )

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/note-repeat-signs",
        endpoint=set_repeat_signs,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )


def _add_spanner_route(
    *, router: APIRouter, note_correction_service: NoteCorrectionService
) -> None:
    def set_spanner(job_id: UUID, spanner_request: SpannerRequest) -> None:
        """Add, move the end of or remove a slur or hairpin, as the next score version."""
        note_correction_service.correct(
            SubmittedCorrection(
                job_id=JobId(job_id),
                correction=_spanner_change(spanner_request),
                seen_score_version=ScoreVersion(spanner_request.score_version),
            )
        )

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/note-spanners",
        endpoint=set_spanner,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )


def _spanner_change(spanner_request: SpannerRequest) -> SpannerChange:
    return SpannerChange(
        element_id=element_id_from_text(spanner_request.element_id),
        expected=reading_of_model(spanner_request.expected),
        kind=spanner_request.spanner_kind,
        expected_end_element_id=_optional_element_id(spanner_request.expected_end_element_id),
        end_element_id=_optional_element_id(spanner_request.end_element_id),
    )


def _optional_element_id(text: str | None) -> ElementId | None:
    return None if text is None else element_id_from_text(text)

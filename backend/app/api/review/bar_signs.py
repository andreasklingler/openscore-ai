"""The routes that change what holds for a whole bar: repeat signs, time, key, the bars."""

from http import HTTPStatus
from uuid import UUID

from fastapi import APIRouter
from pydantic import Field

from app.api.review.notes import NoteRequest
from app.api.review.reading_models import (
    NewTimeSignatureModel,
    RepeatMarksModel,
    TimeSignatureModel,
    reading_of_model,
    repeat_marks_of_model,
    time_signature_of_model,
)
from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import ScoreVersion
from app.domain.review.corrections.user.annotation_changes import (
    RepeatChange,
    TimeSignatureChange,
)
from app.domain.review.corrections.user.bar_change import BarStructureChange
from app.domain.review.corrections.user.key_change import KeySignatureChange
from app.domain.review.corrections.user.user_correction import SubmittedCorrection
from app.domain.review.model.edits.bar_edit_types import BarAction
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.signatures import ALLOWED_FIFTHS, KeySignature
from app.services.review.note_corrections import NoteCorrectionService


class RepeatRequest(NoteRequest):
    """Set the repeat signs and ending of the bar a note or rest stands in."""

    expected_repeat_marks: RepeatMarksModel
    repeat_marks: RepeatMarksModel


class TimeSignatureRequest(NoteRequest):
    """Set the time signature from the bar a note or rest stands in."""

    expected_time_signature: TimeSignatureModel | None
    time_signature: NewTimeSignatureModel


class KeySignatureRequest(NoteRequest):
    """Set the key from the bar a note or rest stands in, as its part writes it."""

    expected_key_fifths: int | None = Field(ge=ALLOWED_FIFTHS[0], le=ALLOWED_FIFTHS[-1])
    key_fifths: int = Field(ge=ALLOWED_FIFTHS[0], le=ALLOWED_FIFTHS[-1])


class BarRequest(NoteRequest):
    """Add a bar next to the bar of a note or rest, or remove that bar."""

    action: BarAction


def create_bar_signs_router(note_correction_service: NoteCorrectionService) -> APIRouter:
    """Build the routes around `note_correction_service`.

    The routes are plain functions, so FastAPI runs them in its thread pool: it writes the
    database, which blocks.
    """
    router = APIRouter(tags=["review"])
    _add_repeat_route(router=router, note_correction_service=note_correction_service)
    _add_time_signature_route(router=router, note_correction_service=note_correction_service)
    _add_key_signature_route(router=router, note_correction_service=note_correction_service)
    _add_bar_route(router=router, note_correction_service=note_correction_service)
    return router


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


def _add_time_signature_route(
    *, router: APIRouter, note_correction_service: NoteCorrectionService
) -> None:
    def set_time_signature(job_id: UUID, time_request: TimeSignatureRequest) -> None:
        """Change the time signature from a note's bar in every part, as the next version."""
        expected_time = time_request.expected_time_signature
        change = TimeSignatureChange(
            element_id=element_id_from_text(time_request.element_id),
            expected=reading_of_model(time_request.expected),
            expected_time_signature=(
                None if expected_time is None else time_signature_of_model(expected_time)
            ),
            time_signature=time_signature_of_model(time_request.time_signature),
        )
        note_correction_service.correct(
            SubmittedCorrection(
                job_id=JobId(job_id),
                correction=change,
                seen_score_version=ScoreVersion(time_request.score_version),
            )
        )

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/note-time-signature",
        endpoint=set_time_signature,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )


def _add_key_signature_route(
    *, router: APIRouter, note_correction_service: NoteCorrectionService
) -> None:
    def set_key_signature(job_id: UUID, key_request: KeySignatureRequest) -> None:
        """Change the key from a note's bar in every part; the notes follow it."""
        expected_fifths = key_request.expected_key_fifths
        change = KeySignatureChange(
            element_id=element_id_from_text(key_request.element_id),
            expected=reading_of_model(key_request.expected),
            expected_key_signature=(
                None if expected_fifths is None else KeySignature(fifths=expected_fifths)
            ),
            key_signature=KeySignature(fifths=key_request.key_fifths),
        )
        note_correction_service.correct(
            SubmittedCorrection(
                job_id=JobId(job_id),
                correction=change,
                seen_score_version=ScoreVersion(key_request.score_version),
            )
        )

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/note-key-signature",
        endpoint=set_key_signature,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )


def _add_bar_route(*, router: APIRouter, note_correction_service: NoteCorrectionService) -> None:
    def change_bars(job_id: UUID, bar_request: BarRequest) -> None:
        """Add or remove a bar in every part, as the next version."""
        change = BarStructureChange(
            element_id=element_id_from_text(bar_request.element_id),
            expected=reading_of_model(bar_request.expected),
            action=bar_request.action,
        )
        note_correction_service.correct(
            SubmittedCorrection(
                job_id=JobId(job_id),
                correction=change,
                seen_score_version=ScoreVersion(bar_request.score_version),
            )
        )

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/note-bars",
        endpoint=change_bars,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )

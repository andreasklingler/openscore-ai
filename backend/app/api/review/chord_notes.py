"""Add a note to a chord."""

from http import HTTPStatus
from typing import Self
from uuid import UUID

from fastapi import APIRouter
from pydantic import Field, model_validator

from app.api.review.notes import NoteRequest
from app.api.review.reading_models import PitchModel, reading_of_model
from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import ScoreVersion
from app.domain.review.corrections.user.user_correction import (
    ChordNoteAddition,
    SubmittedCorrection,
)
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.pitch import Pitch
from app.services.review.note_corrections import NoteCorrectionService


class ChordNoteRequest(NoteRequest):
    """A note to sound together with the one the user saw."""

    pitch: PitchModel = Field(description="The pitch of the new note.")

    @model_validator(mode="after")
    def pitch_can_be_written(self) -> Self:
        """Refuse a pitch the score cannot hold."""
        _pitch_of(self.pitch)
        return self


def _pitch_of(model: PitchModel) -> Pitch:
    return Pitch(step=model.step, alteration=model.alteration, octave=model.octave)


def create_chord_notes_router(note_correction_service: NoteCorrectionService) -> APIRouter:
    """Build the route around `note_correction_service`."""
    router = APIRouter(tags=["review"])

    def add_chord_note(job_id: UUID, chord_note_request: ChordNoteRequest) -> None:
        """Add a note to a note or chord, as the next score version.

        Answers like a correction; 422 also for a rest, or a pitch the chord has already.
        """
        addition = ChordNoteAddition(
            element_id=element_id_from_text(chord_note_request.element_id),
            expected=reading_of_model(chord_note_request.expected),
            pitch=_pitch_of(chord_note_request.pitch),
        )
        note_correction_service.correct(
            SubmittedCorrection(
                job_id=JobId(job_id),
                correction=addition,
                seen_score_version=ScoreVersion(chord_note_request.score_version),
            )
        )

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/chord-notes",
        endpoint=add_chord_note,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )
    return router

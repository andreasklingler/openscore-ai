"""Route for the user's own correction of one note or rest."""

from http import HTTPStatus
from typing import Literal, Self
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION, ScoreVersion
from app.domain.review.corrections.user_correction import NoteCorrection, SubmittedCorrection
from app.domain.score.basics.duration import (
    ALLOWED_DOTS,
    ALLOWED_TUPLET_NOTE_COUNTS,
    Duration,
    NoteValue,
    TupletRatio,
)
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.pitch import ALLOWED_ALTERATIONS, ALLOWED_OCTAVES, Pitch, Step
from app.domain.score.basics.provenance import EventReading, NoteReading, RestReading
from app.services.review.note_corrections import NoteCorrectionService

ELEMENT_ID_MAX_LENGTH = 100


class RequestModel(BaseModel):
    """A part of the request body: unknown fields are refused."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class PitchRequest(RequestModel):
    """A written pitch."""

    step: Step
    alteration: int = Field(ge=ALLOWED_ALTERATIONS[0], le=ALLOWED_ALTERATIONS[-1])
    octave: int = Field(ge=ALLOWED_OCTAVES[0], le=ALLOWED_OCTAVES[-1])


class TupletRequest(RequestModel):
    """How many notes are played in the time of how many."""

    actual_notes: int = Field(ge=ALLOWED_TUPLET_NOTE_COUNTS[0], le=ALLOWED_TUPLET_NOTE_COUNTS[-1])
    normal_notes: int = Field(ge=ALLOWED_TUPLET_NOTE_COUNTS[0], le=ALLOWED_TUPLET_NOTE_COUNTS[-1])


class DurationRequest(RequestModel):
    """A written duration."""

    note_value: NoteValue
    dots: int = Field(ge=ALLOWED_DOTS[0], le=ALLOWED_DOTS[-1])
    tuplet: TupletRequest | None = None


class NoteReadingRequest(RequestModel):
    """What a note says."""

    kind: Literal["note"]
    pitch: PitchRequest
    duration: DurationRequest
    tied_to_next: bool


class RestReadingRequest(RequestModel):
    """What a rest says."""

    kind: Literal["rest"]
    duration: DurationRequest
    is_full_measure: bool


type ReadingRequest = NoteReadingRequest | RestReadingRequest


def _duration_of(request: DurationRequest) -> Duration:
    tuplet = None
    if request.tuplet is not None:
        tuplet = TupletRatio(
            actual_notes=request.tuplet.actual_notes, normal_notes=request.tuplet.normal_notes
        )
    return Duration(note_value=request.note_value, dots=request.dots, tuplet=tuplet)


def _reading_of(request: ReadingRequest) -> EventReading:
    match request:
        case NoteReadingRequest():
            pitch = Pitch(
                step=request.pitch.step,
                alteration=request.pitch.alteration,
                octave=request.pitch.octave,
            )
            return NoteReading(
                pitch=pitch,
                duration=_duration_of(request.duration),
                tied_to_next=request.tied_to_next,
            )
        case RestReadingRequest():
            return RestReading(
                duration=_duration_of(request.duration),
                is_full_measure=request.is_full_measure,
            )


class NoteCorrectionRequest(RequestModel):
    """What one note or rest has to say, and what the user saw there."""

    element_id: str = Field(max_length=ELEMENT_ID_MAX_LENGTH, pattern=r"^[A-Za-z][A-Za-z0-9-]*$")
    score_version: int = Field(
        ge=FIRST_SCORE_VERSION, description="The score version the user was looking at."
    )
    expected: ReadingRequest = Field(discriminator="kind")
    replacement: ReadingRequest = Field(discriminator="kind")

    @model_validator(mode="after")
    def readings_can_be_written(self) -> Self:
        """Refuse a pitch or duration the score cannot hold, as part of request validation."""
        _reading_of(self.expected)
        _reading_of(self.replacement)
        return self


def create_note_corrections_router(note_correction_service: NoteCorrectionService) -> APIRouter:
    """Build the route around `note_correction_service`.

    The route is a plain function, so FastAPI runs it in its thread pool: it writes the
    database, which blocks.
    """
    router = APIRouter(tags=["review"])

    def correct_note(job_id: UUID, correction_request: NoteCorrectionRequest) -> None:
        """Save a correction as the next score version, while the job is `ready_for_review`.

        Answers 409 `score_version_conflict` if the score or the note changed in the meantime,
        and 422 for a pitch or duration that cannot be written.
        """
        correction = NoteCorrection(
            element_id=element_id_from_text(correction_request.element_id),
            expected=_reading_of(correction_request.expected),
            replacement=_reading_of(correction_request.replacement),
        )
        note_correction_service.correct(
            SubmittedCorrection(
                job_id=JobId(job_id),
                correction=correction,
                seen_score_version=ScoreVersion(correction_request.score_version),
            )
        )

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/note-corrections",
        endpoint=correct_note,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )
    return router

"""Routes for single notes: where each is on the pages, and the user's own correction of one."""

from http import HTTPStatus
from typing import Literal, Self
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.api.review.review import BoxResponse, box_response_from_bounding_box
from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION, ScoreVersion
from app.domain.review.corrections.user.user_correction import (
    NoteCorrection,
    NoteInsertion,
    NoteRemoval,
    SubmittedCorrection,
)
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
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.directions import Dynamic
from app.domain.score.marks.spanners import SpannerKind
from app.domain.score.views.note_places import NotePlace, places_of_notes
from app.services.review.note_corrections import NoteCorrectionService
from app.services.review.review_service import ReviewService, ScoreVersionKey

ELEMENT_ID_MAX_LENGTH = 100


class StrictModel(BaseModel):
    """A part of a note: unknown fields are refused."""

    model_config = ConfigDict(
        frozen=True, extra="forbid", json_schema_serialization_defaults_required=True
    )


class PitchModel(StrictModel):
    """A written pitch."""

    step: Step
    alteration: int = Field(ge=ALLOWED_ALTERATIONS[0], le=ALLOWED_ALTERATIONS[-1])
    octave: int = Field(ge=ALLOWED_OCTAVES[0], le=ALLOWED_OCTAVES[-1])


class TupletModel(StrictModel):
    """How many notes are played in the time of how many."""

    actual_notes: int = Field(ge=ALLOWED_TUPLET_NOTE_COUNTS[0], le=ALLOWED_TUPLET_NOTE_COUNTS[-1])
    normal_notes: int = Field(ge=ALLOWED_TUPLET_NOTE_COUNTS[0], le=ALLOWED_TUPLET_NOTE_COUNTS[-1])


class DurationModel(StrictModel):
    """A written duration."""

    note_value: NoteValue
    dots: int = Field(ge=ALLOWED_DOTS[0], le=ALLOWED_DOTS[-1])
    tuplet: TupletModel | None = None


class NoteReadingModel(StrictModel):
    """What a note says."""

    kind: Literal["note"]
    pitch: PitchModel
    duration: DurationModel
    tied_to_next: bool


class RestReadingModel(StrictModel):
    """What a rest says."""

    kind: Literal["rest"]
    duration: DurationModel
    is_full_measure: bool


type ReadingModel = NoteReadingModel | RestReadingModel


def _duration_of(request: DurationModel) -> Duration:
    tuplet = None
    if request.tuplet is not None:
        tuplet = TupletRatio(
            actual_notes=request.tuplet.actual_notes, normal_notes=request.tuplet.normal_notes
        )
    return Duration(note_value=request.note_value, dots=request.dots, tuplet=tuplet)


def reading_of_model(request: ReadingModel) -> EventReading:
    """The reading the request asks for."""
    match request:
        case NoteReadingModel():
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
        case RestReadingModel():
            return RestReading(
                duration=_duration_of(request.duration),
                is_full_measure=request.is_full_measure,
            )


class NoteCorrectionRequest(StrictModel):
    """What one note or rest has to say, and what the user saw there."""

    element_id: str = Field(max_length=ELEMENT_ID_MAX_LENGTH, pattern=r"^[A-Za-z][A-Za-z0-9-]*$")
    score_version: int = Field(
        ge=FIRST_SCORE_VERSION, description="The score version the user was looking at."
    )
    expected: ReadingModel = Field(discriminator="kind")
    replacement: ReadingModel = Field(discriminator="kind")

    @model_validator(mode="after")
    def readings_can_be_written(self) -> Self:
        """Refuse a pitch or duration the score cannot hold, as part of request validation."""
        reading_of_model(self.expected)
        reading_of_model(self.replacement)
        return self


class SpannerResponse(BaseModel):
    """A slur or hairpin that starts at a note."""

    model_config = ConfigDict(frozen=True)

    kind: SpannerKind
    end_element_id: str


class NotePlaceResponse(BaseModel):
    """Where one note or rest is on a page of the uploaded sheet, and what it says."""

    model_config = ConfigDict(frozen=True)

    element_id: str
    page_number: int
    bar_box: BoxResponse
    """Its bar of its part."""
    note_box: BoxResponse
    reading: ReadingModel
    """What it says, to send back as `expected` with a correction."""
    staff_bar_id: str
    """Its bar of one staff; an accidental holds within it."""
    onset: float
    """When it starts, as a fraction of a whole note from the start of the bar."""
    is_in_chord: bool
    is_tied: bool
    is_tied_over_bar_line: bool
    key_alterations: dict[Step, int]
    next_element_ids: list[str]
    syllable: str
    """The first verse with its hyphens; empty if none."""
    further_syllables: list[str]
    """The verses from the second on."""
    dynamic: Dynamic | None
    """The dynamic at its time and staff."""
    words: str
    """The tempo or other words there; empty without any."""
    spanners: list[SpannerResponse]
    """The slurs and hairpins that start at it or its chord."""
    articulations: list[Articulation]


class NotePlacesResponse(BaseModel):
    """The places of the notes and rests of one score version."""

    model_config = ConfigDict(frozen=True)

    notes: list[NotePlaceResponse]


def _duration_model(duration: Duration) -> DurationModel:
    tuplet = None
    if duration.tuplet is not None:
        tuplet = TupletModel(
            actual_notes=duration.tuplet.actual_notes, normal_notes=duration.tuplet.normal_notes
        )
    return DurationModel(note_value=duration.note_value, dots=duration.dots, tuplet=tuplet)


def reading_model(reading: EventReading) -> ReadingModel:
    """The reading as the API writes it."""
    match reading:
        case NoteReading():
            pitch = PitchModel(
                step=reading.pitch.step,
                alteration=reading.pitch.alteration,
                octave=reading.pitch.octave,
            )
            return NoteReadingModel(
                kind="note",
                pitch=pitch,
                duration=_duration_model(reading.duration),
                tied_to_next=reading.tied_to_next,
            )
        case RestReading():
            return RestReadingModel(
                kind="rest",
                duration=_duration_model(reading.duration),
                is_full_measure=reading.is_full_measure,
            )


def _place_response(place: NotePlace) -> NotePlaceResponse:
    return NotePlaceResponse(
        element_id=place.element_id,
        page_number=place.page_number,
        bar_box=box_response_from_bounding_box(place.bar_box),
        note_box=box_response_from_bounding_box(place.note_box),
        reading=reading_model(place.reading),
        key_alterations=dict(place.key_alterations),
        next_element_ids=list(place.next_element_ids),
        syllable=place.syllable,
        further_syllables=list(place.further_syllables),
        dynamic=place.dynamic,
        words=place.words,
        spanners=[
            SpannerResponse(kind=spanner.kind, end_element_id=spanner.end_element_id)
            for spanner in place.spanners
        ],
        articulations=list(place.articulations),
        staff_bar_id=place.staff_bar_id,
        onset=float(place.onset),
        is_in_chord=place.is_in_chord,
        is_tied=place.is_tied,
        is_tied_over_bar_line=place.is_tied_over_bar_line,
    )


def create_note_places_router(review_service: ReviewService) -> APIRouter:
    """Build the route around `review_service`.

    The route is a plain function, so FastAPI runs it in its thread pool: it reads the
    database, which blocks.
    """
    router = APIRouter(tags=["review"])

    def get_note_places(
        job_id: UUID, version: int = Query(ge=FIRST_SCORE_VERSION)
    ) -> NotePlacesResponse:
        """Where each note and rest of one score version is, from `ready_for_review` on."""
        score_version_key = ScoreVersionKey(job_id=JobId(job_id), version=ScoreVersion(version))
        places = places_of_notes(review_service.shown_score_of_version(score_version_key))
        return NotePlacesResponse(notes=[_place_response(place) for place in places])

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/note-places",
        endpoint=get_note_places,
        methods=["GET"],
        response_model=NotePlacesResponse,
    )
    return router


class NoteRequest(StrictModel):
    """A note or rest, and what the user saw there."""

    element_id: str = Field(max_length=ELEMENT_ID_MAX_LENGTH, pattern=r"^[A-Za-z][A-Za-z0-9-]*$")
    score_version: int = Field(
        ge=FIRST_SCORE_VERSION, description="The score version the user was looking at."
    )
    expected: ReadingModel = Field(discriminator="kind")

    @model_validator(mode="after")
    def reading_can_be_written(self) -> Self:
        """Refuse a pitch or duration the score cannot hold."""
        reading_of_model(self.expected)
        return self


class NoteInsertionRequest(NoteRequest):
    """A note or rest to add after another one."""

    content: ReadingModel = Field(discriminator="kind")

    @model_validator(mode="after")
    def content_can_be_written(self) -> Self:
        """Refuse a pitch or duration the score cannot hold."""
        reading_of_model(self.content)
        return self


def _add_removal_route(
    *, router: APIRouter, note_correction_service: NoteCorrectionService
) -> None:
    def remove_note(job_id: UUID, removal_request: NoteRequest) -> None:
        """Take a note or rest out, as the next score version.

        Answers like a correction; 422 also for a chord note or the only note of a bar.
        """
        removal = NoteRemoval(
            element_id=element_id_from_text(removal_request.element_id),
            expected=reading_of_model(removal_request.expected),
        )
        note_correction_service.correct(
            SubmittedCorrection(
                job_id=JobId(job_id),
                correction=removal,
                seen_score_version=ScoreVersion(removal_request.score_version),
            )
        )

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/note-removals",
        endpoint=remove_note,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )


def _add_insertion_route(
    *, router: APIRouter, note_correction_service: NoteCorrectionService
) -> None:
    def insert_note(job_id: UUID, insertion_request: NoteInsertionRequest) -> None:
        """Add a note or rest after another one, as the next score version."""
        insertion = NoteInsertion(
            element_id=element_id_from_text(insertion_request.element_id),
            expected=reading_of_model(insertion_request.expected),
            content=reading_of_model(insertion_request.content),
        )
        note_correction_service.correct(
            SubmittedCorrection(
                job_id=JobId(job_id),
                correction=insertion,
                seen_score_version=ScoreVersion(insertion_request.score_version),
            )
        )

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/note-insertions",
        endpoint=insert_note,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )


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
            expected=reading_of_model(correction_request.expected),
            replacement=reading_of_model(correction_request.replacement),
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
    _add_removal_route(router=router, note_correction_service=note_correction_service)
    _add_insertion_route(router=router, note_correction_service=note_correction_service)
    return router

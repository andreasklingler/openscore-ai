"""Route for where each note of a score version is on the uploaded pages."""

from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict

from app.api.review import BoxResponse, box_response_from_bounding_box
from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION, ScoreVersion
from app.domain.score.views.note_places import places_of_notes
from app.services.review.review_service import ReviewService, ScoreVersionKey


class NotePlaceResponse(BaseModel):
    """Where one note or rest is on a page of the uploaded sheet."""

    model_config = ConfigDict(frozen=True)

    element_id: str
    page_number: int
    bar_box: BoxResponse
    """Its bar of its part."""
    note_box: BoxResponse


class NotePlacesResponse(BaseModel):
    """The places of the notes and rests of one score version."""

    model_config = ConfigDict(frozen=True)

    notes: list[NotePlaceResponse]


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
        return NotePlacesResponse(
            notes=[
                NotePlaceResponse(
                    element_id=place.element_id,
                    page_number=place.page_number,
                    bar_box=box_response_from_bounding_box(place.bar_box),
                    note_box=box_response_from_bounding_box(place.note_box),
                )
                for place in places
            ]
        )

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/note-places",
        endpoint=get_note_places,
        methods=["GET"],
        response_model=NotePlacesResponse,
    )
    return router

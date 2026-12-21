"""Review routes: the review state of a job, its page images and its score as MusicXML."""

from enum import StrEnum
from http import HTTPStatus
from typing import Annotated, assert_never
from uuid import UUID

from fastapi import APIRouter, Path, Query, Response
from pydantic import BaseModel, ConfigDict

from app.domain.jobs import JobId, JobState
from app.domain.review.issues import (
    IssueLevel,
    RetryPage,
    ReviewIssue,
    SuggestedAction,
    SuggestedFix,
)
from app.domain.score.element_provenance import provenance_of_element
from app.domain.score.provenance import FIRST_PAGE_NUMBER, BoundingBox
from app.domain.score.score import Score
from app.domain.score_versions import FIRST_SCORE_VERSION, ScoreVersion
from app.services.review_service import ReviewService, ReviewState, ScoreVersionKey

REVIEW_PATH = "/api/v1/jobs/{job_id}/review"
PAGE_IMAGE_PATH = "/api/v1/jobs/{job_id}/pages/{page_number}/image"
SCORE_MUSICXML_PATH = "/api/v1/jobs/{job_id}/score.musicxml"
PNG_MEDIA_TYPE = "image/png"
# The media type registered for uncompressed MusicXML.
MUSICXML_MEDIA_TYPE = "application/vnd.recordare.musicxml+xml"


class SuggestedActionKind(StrEnum):
    """What the user can do about an issue besides keeping it."""

    FIX = "fix"
    """Accept the suggested fix, described in `fix_description`."""

    RETRY_PAGE = "retry_page"
    """Read the issue's page again."""


class BoxResponse(BaseModel):
    """A rectangle on the page image, relative to the page size: (0, 0) is the top left."""

    model_config = ConfigDict(frozen=True)

    x0: float
    y0: float
    x1: float
    y1: float


class ReviewIssueResponse(BaseModel):
    """One open issue, with what the review screen needs to show it.

    The fix's edits are never sent: accepting a fix applies the server's own issue.
    """

    model_config = ConfigDict(frozen=True)

    issue_id: str
    check_name: str
    level: IssueLevel
    target_id: str | None
    page_number: int | None
    measure_index: int | None
    message: str
    box: BoxResponse | None
    suggested_action: SuggestedActionKind | None
    fix_description: str | None


class ReviewStateResponse(BaseModel):
    """The review of a job: its current score version and the open issues, in review order."""

    model_config = ConfigDict(frozen=True)

    score_version: int
    job_state: JobState
    open_issues: list[ReviewIssueResponse]
    decided_count: int
    failed_page_numbers: list[int]


def box_response_from_bounding_box(bounding_box: BoundingBox) -> BoxResponse:
    """Describe a box on the page image for the API."""
    return BoxResponse(
        x0=bounding_box.x0, y0=bounding_box.y0, x1=bounding_box.x1, y1=bounding_box.y1
    )


def review_issue_response_from_issue(*, issue: ReviewIssue, score: Score) -> ReviewIssueResponse:
    """Describe an issue for the review screen.

    Args:
        issue: The issue, found on `score`.
        score: The score the issue was found on; the box comes from the target's provenance.

    Returns:
        The issue with its box (none for page and score issues, or a part target) and the
        kind and description of its suggested action.
    """
    box = _box_of_target(issue=issue, score=score)
    measure_index = None if issue.position is None else issue.position.measure_index
    suggested_action = _suggested_action_kind(issue.suggested_action)
    fix_description = _fix_description(issue.suggested_action)
    return ReviewIssueResponse(
        issue_id=issue.issue_id,
        check_name=issue.check_name,
        level=issue.level,
        target_id=issue.target_id,
        page_number=issue.page_number,
        measure_index=measure_index,
        message=issue.message,
        box=box,
        suggested_action=suggested_action,
        fix_description=fix_description,
    )


def review_state_response_from_review_state(review_state: ReviewState) -> ReviewStateResponse:
    """Describe a review state for the API."""
    issue_responses = [
        review_issue_response_from_issue(issue=issue, score=review_state.score)
        for issue in review_state.open_issues
    ]
    return ReviewStateResponse(
        score_version=review_state.score_version,
        job_state=review_state.job_state,
        open_issues=issue_responses,
        decided_count=review_state.decided_count,
        # The spec calls the pages missing from the score "failed pages" in the API.
        failed_page_numbers=sorted(review_state.missing_page_numbers),
    )


def _suggested_action_kind(
    suggested_action: SuggestedAction | None,
) -> SuggestedActionKind | None:
    match suggested_action:
        case SuggestedFix():
            return SuggestedActionKind.FIX
        case RetryPage():
            return SuggestedActionKind.RETRY_PAGE
        case None:
            return None
        case _:
            assert_never(suggested_action)


def _fix_description(suggested_action: SuggestedAction | None) -> str | None:
    if isinstance(suggested_action, SuggestedFix):
        return suggested_action.description
    return None


def _box_of_target(*, issue: ReviewIssue, score: Score) -> BoxResponse | None:
    if issue.target_id is None:
        return None
    provenance = provenance_of_element(score=score, element_id=issue.target_id)
    if provenance is None:
        return None
    return box_response_from_bounding_box(provenance.bounding_box)


def create_review_router(review_service: ReviewService) -> APIRouter:
    """Build the review routes around `review_service`.

    The file routes are plain functions, so FastAPI runs them in its thread pool: they read the
    database and files, which block. The review state route is async, because review layers
    are async; the service moves its database work to a thread itself.
    """
    router = APIRouter(tags=["review"])

    async def get_review_state(job_id: UUID) -> ReviewStateResponse:
        """Re-run the checks on the current score version and return the open issues.

        Answers 409 `job_state_conflict` unless the job is `ready_for_review` or
        `retrying_page`.
        """
        review_state = await review_service.get_review_state(JobId(job_id))
        return review_state_response_from_review_state(review_state)

    def get_page_image(
        job_id: UUID, page_number: Annotated[int, Path(ge=FIRST_PAGE_NUMBER)]
    ) -> Response:
        """Return one page image of the job as PNG, in any state after `preparing`."""
        png_bytes = review_service.load_page_image(job_id=JobId(job_id), page_number=page_number)
        return Response(content=png_bytes, media_type=PNG_MEDIA_TYPE)

    def get_score_musicxml(
        job_id: UUID, version: Annotated[int, Query(ge=FIRST_SCORE_VERSION)]
    ) -> Response:
        """Return one score version as MusicXML, for rendering, from `ready_for_review` on.

        The version is part of the URL, so the browser never shows a cached older score.
        """
        score_version_key = ScoreVersionKey(job_id=JobId(job_id), version=ScoreVersion(version))
        musicxml_bytes = review_service.musicxml_of_score_version(score_version_key)
        return Response(content=musicxml_bytes, media_type=MUSICXML_MEDIA_TYPE)

    router.add_api_route(
        path=REVIEW_PATH,
        endpoint=get_review_state,
        methods=["GET"],
        response_model=ReviewStateResponse,
    )
    router.add_api_route(
        path=PAGE_IMAGE_PATH,
        endpoint=get_page_image,
        methods=["GET"],
        response_class=Response,
        responses={HTTPStatus.OK: {"content": {PNG_MEDIA_TYPE: {}}}},
    )
    router.add_api_route(
        path=SCORE_MUSICXML_PATH,
        endpoint=get_score_musicxml,
        methods=["GET"],
        response_class=Response,
        responses={HTTPStatus.OK: {"content": {MUSICXML_MEDIA_TYPE: {}}}},
    )
    return router

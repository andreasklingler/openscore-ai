"""Review routes: review state, decisions, page retry, finishing, page images and MusicXML."""

from collections.abc import Mapping
from enum import StrEnum
from http import HTTPStatus
from typing import Annotated, assert_never
from uuid import UUID

from fastapi import APIRouter, Path, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from app.api.shared.media_types import MUSICXML_MEDIA_TYPE, PNG_MEDIA_TYPE
from app.api.uploads.jobs import JobResponse, job_response_from_job_with_pages
from app.core.config import ModelPrice
from app.domain.jobs.job import JobId, JobState
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION, ScoreVersion
from app.domain.review.handling.issue_place import part_and_voice_of_issue, part_name_of_issue
from app.domain.review.model.decisions import DecisionKind, ReviewDecision
from app.domain.review.model.issue_id import IssueId
from app.domain.review.model.issues import (
    IssueLevel,
    PartSheetPlace,
    RetryPage,
    ReviewIssue,
    SuggestedAction,
    SuggestedFix,
)
from app.domain.score.basics.provenance import FIRST_PAGE_NUMBER, BoundingBox
from app.domain.score.model.element_provenance import provenance_of_element
from app.domain.score.model.events import notes_and_rests_of_event
from app.domain.score.model.score import Score
from app.domain.score.views.staff_numbers import staff_numbers_of_part
from app.services.review.review_service import (
    IssueDecision,
    ReviewService,
    ReviewState,
    ScoreVersionKey,
)

REVIEW_PATH = "/api/v1/jobs/{job_id}/review"
DECISIONS_PATH = "/api/v1/jobs/{job_id}/decisions"
FINISH_REVIEW_PATH = "/api/v1/jobs/{job_id}/review/finish"
PAGE_RETRY_PATH = "/api/v1/jobs/{job_id}/pages/{page_number}/retry"
# Issue ids are short (check name, element id, finding key); the limit only bounds input size.
ISSUE_ID_MAX_LENGTH = 500
PAGE_IMAGE_PATH = "/api/v1/jobs/{job_id}/pages/{page_number}/image"
SCORE_MUSICXML_PATH = "/api/v1/jobs/{job_id}/score.musicxml"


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


class PartSheetPlaceResponse(BaseModel):
    """Where a part sheet has the passage of an issue."""

    model_config = ConfigDict(frozen=True)

    source_number: int
    file_name: str
    page_number: int
    box: BoxResponse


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
    part_label: str | None
    """The part and voice the issue is about, such as `Alto` or `S/A voice 2`."""
    part_name: str | None
    """The name of the part the issue is about, to filter the list by."""
    box: BoxResponse | None
    suggested_action: SuggestedActionKind | None
    fix_description: str | None
    other_fix_descriptions: list[str]
    """Further fixes to choose from, numbered from 1 in `ReviewDecisionRequest.fix_index`."""
    is_pre_corrected: bool
    """The score already holds a correction; keeping the issue keeps it."""
    is_handled_automatically: bool
    """Not a case to decide: listed apart from the open cases."""
    undo_fix_index: int | None
    """Which offered fix takes back the automatic correction, as `fix_index`."""
    highlight_element_ids: list[str]
    """What to highlight in the drawn score instead of the target: the notes and rests of a
    measure issue where the score has several parts, because a drawn measure spans all parts."""
    empty_bar_staff_indexes: list[int]
    """For a measure issue whose bar has no note or rest to name in `highlight_element_ids`:
    the staves of the part, counted from 0 at the top of the drawn score."""
    part_sheet_place: PartSheetPlaceResponse | None
    """For a difference to a part sheet: the sheet's page to show beside the score's."""


class ReviewStateResponse(BaseModel):
    """The review of a job: its current score version and the open issues, in review order.

    `title`, `composer` and `date_text` are the current score version's, `None` where not known.
    """

    model_config = ConfigDict(frozen=True)

    score_version: int
    title: str | None
    composer: str | None
    date_text: str | None
    job_state: JobState
    open_issues: list[ReviewIssueResponse]
    decided_count: int
    failed_page_numbers: list[int]
    corrected_element_ids: list[str]
    """Notes and rests corrected automatically and not decided on, to mark in the score."""
    is_checking_part_sheets: bool
    """The AI still checks a part sheet against the score, so the issues will change."""
    ai_revision: str
    """Changes with the AI's answers, which can change the drawing of one score version."""
    is_rechecking: bool
    """The score is still being checked, so the issues will change."""


class ReviewDecisionRequest(BaseModel):
    """The user's decision on one open issue.

    Only the issue id is sent, never a fix: accepting applies the server's own issue.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    issue_id: str = Field(min_length=1, max_length=ISSUE_ID_MAX_LENGTH)
    kind: DecisionKind
    score_version: int = Field(
        ge=FIRST_SCORE_VERSION, description="The score version the user was looking at."
    )
    fix_index: int | None = Field(
        default=None,
        ge=0,
        description="Left out to accept `fix_description`; else one of the other fixes, from 1.",
    )


def issue_decision_from_request(
    *, job_id: JobId, decision_request: ReviewDecisionRequest
) -> IssueDecision:
    """Turn a decision request for a job into the service's input."""
    decision = ReviewDecision(
        issue_id=IssueId(decision_request.issue_id),
        kind=decision_request.kind,
        fix_index=decision_request.fix_index or 0,
    )
    return IssueDecision(
        job_id=job_id,
        decision=decision,
        seen_score_version=ScoreVersion(decision_request.score_version),
    )


def box_response_from_bounding_box(bounding_box: BoundingBox) -> BoxResponse:
    """Describe a box on the page image for the API."""
    return BoxResponse(
        x0=bounding_box.x0, y0=bounding_box.y0, x1=bounding_box.x1, y1=bounding_box.y1
    )


def _part_sheet_place_response(place: PartSheetPlace | None) -> PartSheetPlaceResponse | None:
    if place is None:
        return None
    return PartSheetPlaceResponse(
        source_number=place.source_number,
        file_name=place.file_name,
        page_number=place.page_number,
        box=box_response_from_bounding_box(place.bounding_box),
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
        part_label=part_and_voice_of_issue(issue=issue, score=score),
        part_name=part_name_of_issue(issue=issue, score=score),
        box=box,
        suggested_action=suggested_action,
        fix_description=fix_description,
        other_fix_descriptions=[fix.description for fix in issue.other_fixes],
        is_pre_corrected=issue.is_pre_corrected,
        is_handled_automatically=issue.is_handled_automatically,
        undo_fix_index=issue.undo_fix_index(),
        highlight_element_ids=_highlight_element_ids(issue=issue, score=score),
        empty_bar_staff_indexes=_empty_bar_staff_indexes(issue=issue, score=score),
        part_sheet_place=_part_sheet_place_response(issue.part_sheet_place),
    )


def review_state_response_from_review_state(review_state: ReviewState) -> ReviewStateResponse:
    """Describe a review state for the API."""
    issue_responses = [
        review_issue_response_from_issue(issue=issue, score=review_state.score)
        for issue in review_state.open_issues
    ]
    score = review_state.score
    return ReviewStateResponse(
        score_version=review_state.score_version,
        title=score.title,
        composer=score.composer,
        date_text=score.date_text,
        job_state=review_state.job_state,
        open_issues=issue_responses,
        decided_count=review_state.decided_count,
        # The spec calls the pages missing from the score "failed pages" in the API.
        failed_page_numbers=sorted(review_state.missing_page_numbers),
        corrected_element_ids=sorted(review_state.corrected_element_ids),
        is_checking_part_sheets=review_state.is_checking_part_sheets,
        ai_revision=review_state.ai_revision,
        is_rechecking=review_state.is_rechecking,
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


def _needs_listed_highlights(*, issue: ReviewIssue, score: Score) -> bool:
    """A drawn measure spans all parts, so its target id alone would highlight too much."""
    return issue.level is IssueLevel.MEASURE and len(score.parts) > 1


def _highlight_element_ids(*, issue: ReviewIssue, score: Score) -> list[str]:
    if not _needs_listed_highlights(issue=issue, score=score):
        return []
    return [
        element.element_id
        for part in score.parts
        for measure in part.measures
        if measure.element_id == issue.target_id
        for voice in measure.voices
        for event in voice.events
        for element in notes_and_rests_of_event(event)
    ]


def _empty_bar_staff_indexes(*, issue: ReviewIssue, score: Score) -> list[int]:
    if not _needs_listed_highlights(issue=issue, score=score):
        return []
    if _highlight_element_ids(issue=issue, score=score):
        return []
    staves_above = 0
    for part in score.parts:
        staff_count = len(staff_numbers_of_part(part))
        if any(measure.element_id == issue.target_id for measure in part.measures):
            return list(range(staves_above, staves_above + staff_count))
        staves_above += staff_count
    return []


def _box_of_target(*, issue: ReviewIssue, score: Score) -> BoxResponse | None:
    if issue.target_id is None:
        return None
    provenance = provenance_of_element(score=score, element_id=issue.target_id)
    if provenance is None:
        return None
    return box_response_from_bounding_box(provenance.bounding_box)


def create_review_router(
    *, review_service: ReviewService, model_prices: Mapping[str, ModelPrice]
) -> APIRouter:
    """Build the review routes around `review_service`.

    `model_prices` price the AI usage in the job responses.

    The file routes and finishing are plain functions, so FastAPI runs them in its thread pool:
    they read the database and files, which block. The review state and decision routes are
    async, because review layers are async; the service moves its database work to a thread
    itself.
    """
    router = APIRouter(tags=["review"])

    async def get_review_state(job_id: UUID) -> ReviewStateResponse:
        """Re-run the checks on the current score version and return the open issues.

        Answers 409 `job_state_conflict` unless the job is `ready_for_review` or
        `retrying_page`.
        """
        review_state = await review_service.get_review_state(JobId(job_id))
        return review_state_response_from_review_state(review_state)

    async def decide_issue(
        job_id: UUID, decision_request: ReviewDecisionRequest
    ) -> ReviewStateResponse:
        """Accept or keep one open issue on the version the user saw; return the new state.

        Answers 409 `job_state_conflict` unless the job is `ready_for_review`, 409
        `score_version_conflict` for an old version, 409 `issue_not_open`, 422
        `no_suggested_fix` and 422 `use_page_retry`.
        """
        issue_decision = issue_decision_from_request(
            job_id=JobId(job_id), decision_request=decision_request
        )
        review_state = await review_service.decide_issue(issue_decision)
        return review_state_response_from_review_state(review_state)

    def retry_page(
        job_id: UUID, page_number: Annotated[int, Path(ge=FIRST_PAGE_NUMBER)]
    ) -> JobResponse:
        """Queue a failed page to be read again; the job is `retrying_page` until it is done.

        Answers 409 `job_state_conflict` unless the job is `ready_for_review`, 404 `not_found`
        for an unknown page and 409 `page_not_failed` unless the page is `failed`.
        """
        job_with_pages = review_service.queue_page_retry(
            job_id=JobId(job_id), page_number=page_number
        )
        return job_response_from_job_with_pages(
            job_with_pages=job_with_pages, model_prices=model_prices
        )

    def finish_review(job_id: UUID) -> JobResponse:
        """Mark the job reviewed, open issues left as transcribed; it can't be reopened.

        Answers 409 `job_state_conflict` unless the job is `ready_for_review`.
        """
        job_with_pages = review_service.finish_review(JobId(job_id))
        return job_response_from_job_with_pages(
            job_with_pages=job_with_pages, model_prices=model_prices
        )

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
        path=DECISIONS_PATH,
        endpoint=decide_issue,
        methods=["POST"],
        response_model=ReviewStateResponse,
    )
    router.add_api_route(
        path=PAGE_RETRY_PATH,
        endpoint=retry_page,
        methods=["POST"],
        response_model=JobResponse,
        status_code=HTTPStatus.ACCEPTED,
    )
    router.add_api_route(
        path=FINISH_REVIEW_PATH,
        endpoint=finish_review,
        methods=["POST"],
        response_model=JobResponse,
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

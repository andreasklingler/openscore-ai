"""Routes that put an added scan into the score and take it out again."""

from http import HTTPStatus
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field

from app.domain.jobs.job import JobId
from app.domain.jobs.part_sheet import PartSheetKey
from app.domain.jobs.score_versions import ScoreVersion
from app.domain.placement.merging import PagePlacement
from app.domain.placement.suggestion import PageKind
from app.services.part_sheets.scan_placement import (
    ScanAddition,
    ScanPlacementService,
    ScanRemoval,
    SuggestedPlacement,
)

PLACEMENT_PATH = "/api/v1/jobs/{job_id}/part-sheets/{source_number}/placement"


class PageSuggestionResponse(BaseModel):
    """What one page of a scan probably is."""

    model_config = ConfigDict(frozen=True)

    page_number: int
    kind: PageKind
    first_bar_index: int
    """The score bar, from 0, that the page starts at."""
    bar_count: int


class PlacementSuggestionResponse(BaseModel):
    """What a scan probably is, seen against one score version."""

    model_config = ConfigDict(frozen=True)

    score_version: int
    score_bar_count: int
    can_be_added: bool
    """Whether the scan has every part of the score."""
    is_part_sheet: bool
    pages: list[PageSuggestionResponse]


class PagePlacementRequest(BaseModel):
    """Where one page of the scan goes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    page_number: int = Field(ge=1)
    first_bar_index: int = Field(ge=0)
    replaced_bar_count: int = Field(ge=0)


class ScanAdditionRequest(BaseModel):
    """The pages to add; a page left out is skipped."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    score_version: int = Field(ge=1)
    """The version the user saw."""
    pages: list[PagePlacementRequest] = Field(min_length=1)


def create_scan_placement_router(*, scan_placement_service: ScanPlacementService) -> APIRouter:
    """Build the routes of placing scans.

    Plain functions, so FastAPI runs them in its thread pool: saving a score takes a while.
    """
    router = APIRouter(tags=["part sheets"])

    def suggest_placement(job_id: UUID, source_number: int) -> PlacementSuggestionResponse:
        """What each page of a read scan probably is."""
        key = PartSheetKey(job_id=JobId(job_id), source_number=source_number)
        return _suggestion_response(scan_placement_service.suggest(key))

    router.add_api_route(
        path=PLACEMENT_PATH,
        endpoint=suggest_placement,
        methods=["GET"],
        response_model=PlacementSuggestionResponse,
    )
    _add_change_routes(router=router, scan_placement_service=scan_placement_service)
    return router


def _add_change_routes(*, router: APIRouter, scan_placement_service: ScanPlacementService) -> None:
    def add_to_score(job_id: UUID, source_number: int, request: ScanAdditionRequest) -> None:
        """Add pages of the scan to the score, as the next score version."""
        addition = ScanAddition(
            key=PartSheetKey(job_id=JobId(job_id), source_number=source_number),
            seen_score_version=ScoreVersion(request.score_version),
            placements=tuple(map(_page_placement, request.pages)),
        )
        scan_placement_service.add(addition)

    def remove_from_score(
        job_id: UUID, source_number: int, score_version: int = Query(ge=1)
    ) -> None:
        """Take the scan out of the score again, as the next score version."""
        removal = ScanRemoval(
            key=PartSheetKey(job_id=JobId(job_id), source_number=source_number),
            seen_score_version=ScoreVersion(score_version),
        )
        scan_placement_service.remove(removal)

    router.add_api_route(
        path=PLACEMENT_PATH,
        endpoint=add_to_score,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )
    router.add_api_route(
        path=PLACEMENT_PATH,
        endpoint=remove_from_score,
        methods=["DELETE"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )


def _page_placement(page: PagePlacementRequest) -> PagePlacement:
    return PagePlacement(
        page_number=page.page_number,
        first_bar_index=page.first_bar_index,
        replaced_bar_count=page.replaced_bar_count,
    )


def _suggestion_response(suggested: SuggestedPlacement) -> PlacementSuggestionResponse:
    pages = [
        PageSuggestionResponse(
            page_number=page.page_number,
            kind=page.kind,
            first_bar_index=page.first_bar_index,
            bar_count=page.bar_count,
        )
        for page in suggested.suggestion.pages
    ]
    return PlacementSuggestionResponse(
        score_version=suggested.score_version,
        score_bar_count=suggested.score_bar_count,
        can_be_added=suggested.can_be_added,
        is_part_sheet=suggested.suggestion.is_part_sheet,
        pages=pages,
    )

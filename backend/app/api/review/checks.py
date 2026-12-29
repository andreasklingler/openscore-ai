"""The routes of the checks the user starts on selected bars, and of their proposals."""

from http import HTTPStatus
from typing import Self
from uuid import UUID

import anyio.to_thread
from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.api.review.history import BarChangeResponse, bar_change_response
from app.domain.jobs.job import JobId
from app.domain.proposals.selection import BarSelection
from app.domain.review.ai_solving.resolutions import Certainty
from app.domain.score.basics.element_id import ElementId
from app.services.review.bars_to_judge import (
    CheckBasis,
    CheckDoubts,
    CheckRequest,
    SheetComparison,
    UserFact,
)
from app.services.review.proposal_review import OpenProposal, ProposalAnswer, ProposalService
from app.services.review.selection_checks import (
    CheckProgress,
    CheckState,
    SelectionCheckService,
)

MOST_SELECTED_BARS = 5000
MOST_PARTS = 100
MOST_STATEMENT_CHARACTERS = 500


class FactRequest(BaseModel):
    """Something the user knows about the selected bars."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    statement: str = Field(min_length=1, max_length=MOST_STATEMENT_CHARACTERS)
    same_as_bar_index: int | None = Field(ge=0, le=MOST_SELECTED_BARS)
    """Set if the selected bars repeat the bars from this one on, counted from 0."""


class SelectionRequest(BaseModel):
    """The bars the user selected, as drawn: counted from 0."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    bar_indices: list[int] = Field(min_length=1, max_length=MOST_SELECTED_BARS)
    part_ids: list[str] = Field(max_length=MOST_PARTS)
    """Empty means all parts."""
    sheet_source_number: int | None = None
    """Set to compare the bars with this part sheet instead of checking their doubts."""
    fact: FactRequest | None = None
    """Set to tell the AI something about the bars, which it then checks every note against."""

    @model_validator(mode="after")
    def _has_one_basis(self) -> Self:
        if self.sheet_source_number is not None and self.fact is not None:
            message = "Either compare with a part sheet or tell the AI something, not both."
            raise ValueError(message)
        return self


class CheckEstimateResponse(BaseModel):
    """What a check would do."""

    model_config = ConfigDict(frozen=True)

    bar_count: int
    cost_usd: float | None
    is_ai_enabled: bool


class CheckProgressResponse(BaseModel):
    """How far a check is."""

    model_config = ConfigDict(frozen=True)

    state: CheckState
    bar_count: int
    judged_count: int
    unjudged_count: int


class ProposalResponse(BaseModel):
    """A change the AI proposes to one bar of one voice."""

    model_config = ConfigDict(frozen=True)

    proposal_id: int
    certainty: Certainty
    change: BarChangeResponse


class ChecksResponse(BaseModel):
    """The job's check and what is open from it."""

    model_config = ConfigDict(frozen=True)

    progress: CheckProgressResponse | None
    proposals: list[ProposalResponse]
    dropped_count: int
    """Unanswered proposals that no longer fit because their bar changed since the last check."""


class ProposalAnswerRequest(BaseModel):
    """The proposals the user answers."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    proposal_ids: list[int] = Field(min_length=1, max_length=MOST_SELECTED_BARS)


def create_checks_router(
    *, selection_check_service: SelectionCheckService, proposal_service: ProposalService
) -> APIRouter:
    """Build the routes of the checks and their proposals."""
    router = APIRouter(tags=["review"])
    _add_estimate_route(router=router, selection_check_service=selection_check_service)
    _add_run_routes(router=router, selection_check_service=selection_check_service)
    _add_read_route(
        router=router,
        selection_check_service=selection_check_service,
        proposal_service=proposal_service,
    )
    _add_answer_routes(router=router, proposal_service=proposal_service)
    return router


def _add_estimate_route(
    *, router: APIRouter, selection_check_service: SelectionCheckService
) -> None:
    async def estimate_check(job_id: UUID, selection: SelectionRequest) -> CheckEstimateResponse:
        """How many bars a check would judge, and about what it costs."""
        estimate = await selection_check_service.estimate(
            _check_request(job_id=job_id, selection=selection)
        )
        return CheckEstimateResponse(
            bar_count=estimate.bar_count,
            cost_usd=estimate.cost_usd,
            is_ai_enabled=estimate.is_ai_enabled,
        )

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/checks/estimate",
        endpoint=estimate_check,
        methods=["POST"],
        response_model=CheckEstimateResponse,
    )


def _add_run_routes(*, router: APIRouter, selection_check_service: SelectionCheckService) -> None:
    async def start_check(job_id: UUID, selection: SelectionRequest) -> CheckProgressResponse:
        """Start a check, which runs on; 409 if one already runs or the AI is off."""
        progress = await selection_check_service.start(
            _check_request(job_id=job_id, selection=selection)
        )
        return _progress_response(progress)

    async def cancel_check(job_id: UUID) -> None:
        """Stop the check; proposals made so far stay."""
        selection_check_service.cancel(JobId(job_id))

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/checks",
        endpoint=start_check,
        methods=["POST"],
        status_code=HTTPStatus.ACCEPTED,
        response_model=CheckProgressResponse,
    )
    router.add_api_route(
        path="/api/v1/jobs/{job_id}/checks/cancel",
        endpoint=cancel_check,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )


def _add_read_route(
    *,
    router: APIRouter,
    selection_check_service: SelectionCheckService,
    proposal_service: ProposalService,
) -> None:
    async def get_checks(job_id: UUID) -> ChecksResponse:
        """The progress of the check and the open proposals."""
        # The progress first: a check that finishes meanwhile is read as still running.
        progress = selection_check_service.progress(JobId(job_id))
        proposals = await anyio.to_thread.run_sync(proposal_service.list_proposals, JobId(job_id))
        return ChecksResponse(
            progress=None if progress is None else _progress_response(progress),
            proposals=list(map(_proposal_response, proposals.open_proposals)),
            dropped_count=proposals.dropped_count,
        )

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/checks",
        endpoint=get_checks,
        methods=["GET"],
        response_model=ChecksResponse,
    )


def _add_answer_routes(*, router: APIRouter, proposal_service: ProposalService) -> None:
    def accept_proposals(job_id: UUID, answer: ProposalAnswerRequest) -> None:
        """Change the score as proposed; each bar is then the user's own correction."""
        proposal_service.accept(_answer(job_id=job_id, answer=answer))

    def reject_proposals(job_id: UUID, answer: ProposalAnswerRequest) -> None:
        """Keep the score; the same change is not proposed again."""
        proposal_service.reject(_answer(job_id=job_id, answer=answer))

    router.add_api_route(
        path="/api/v1/jobs/{job_id}/proposals/accept",
        endpoint=accept_proposals,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )
    router.add_api_route(
        path="/api/v1/jobs/{job_id}/proposals/reject",
        endpoint=reject_proposals,
        methods=["POST"],
        status_code=HTTPStatus.NO_CONTENT,
        response_model=None,
    )


def _check_request(*, job_id: UUID, selection: SelectionRequest) -> CheckRequest:
    return CheckRequest(
        job_id=JobId(job_id),
        selection=BarSelection(
            measure_indices=frozenset(selection.bar_indices),
            part_ids=frozenset(map(ElementId, selection.part_ids)),
        ),
        basis=_check_basis(selection),
    )


def _check_basis(selection: SelectionRequest) -> CheckBasis:
    if selection.fact is not None:
        return UserFact(
            statement=selection.fact.statement,
            same_as_bar_index=selection.fact.same_as_bar_index,
        )
    if selection.sheet_source_number is not None:
        return SheetComparison(source_number=selection.sheet_source_number)
    return CheckDoubts()


def _answer(*, job_id: UUID, answer: ProposalAnswerRequest) -> ProposalAnswer:
    return ProposalAnswer(job_id=JobId(job_id), proposal_ids=frozenset(answer.proposal_ids))


def _progress_response(progress: CheckProgress) -> CheckProgressResponse:
    return CheckProgressResponse(
        state=progress.state,
        bar_count=progress.bar_count,
        judged_count=progress.judged_count,
        unjudged_count=progress.unjudged_count,
    )


def _proposal_response(proposal: OpenProposal) -> ProposalResponse:
    return ProposalResponse(
        proposal_id=proposal.stored.proposal_id,
        certainty=proposal.stored.proposal.certainty,
        change=bar_change_response(proposal.change),
    )

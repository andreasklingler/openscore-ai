"""Which bars of the user's selection a check or a comparison puts to the AI."""

from dataclasses import dataclass

import anyio.to_thread
from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.content_hash import ContentHash
from app.domain.jobs.job import JobId, JobState, JobStateConflictError
from app.domain.jobs.part_sheet import PartSheetKey
from app.domain.proposals.selection import (
    BarSelection,
    SelectionToCheck,
    differing_bars_in_selection,
    doubtful_bars_in_selection,
)
from app.domain.review.ai_solving.resolutions import DoubtfulBar
from app.domain.score.model.score import Score
from app.services.review.review_service import PartSheetDoubts, ReviewService, ReviewState
from app.storage.repositories.part_sheet_repository import PartSheetRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckRequest:
    """The bars of a job the user selected.

    Attributes:
        job_id: The job.
        selection: The bars and parts.
        sheet_source_number: The part sheet to compare them with; None checks their doubts.
    """

    job_id: JobId
    selection: BarSelection
    sheet_source_number: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedSheet:
    """The part sheet the selected bars are compared with."""

    source_number: int
    score: Score
    page_image_hashes: tuple[ContentHash, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class BarsToJudge:
    """The bars to put to the AI, and what is known about them.

    Attributes:
        job_id: The job.
        review_state: The review the selection was made on.
        to_check: The score, the doubts or differences asked about, and the selection.
        bars: The selected bars that have one of them.
        sheet: Set for a comparison.
    """

    job_id: JobId
    review_state: ReviewState
    to_check: SelectionToCheck
    bars: tuple[DoubtfulBar, ...]
    sheet: ComparedSheet | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class _SheetDifferences:
    """What a matched sheet says differently, and the sheet itself."""

    doubts: PartSheetDoubts
    sheet: ComparedSheet


class BarFinder:
    """Finds the bars to judge in the current review of a job."""

    def __init__(
        self, *, session_factory: sessionmaker[Session], review_service: ReviewService
    ) -> None:
        """Use the given database and review service."""
        self._session_factory = session_factory
        self._review_service = review_service

    async def find(self, request: CheckRequest) -> BarsToJudge:
        """The selected bars with a doubt, or with a difference to the request's part sheet.

        Raises:
            JobNotFoundError: If there is no job with the request's job id.
            JobStateConflictError: If the job is not `ready_for_review`, or the part sheet is
                not matched to a part.
        """
        state = await self._review_service.get_review_state(request.job_id)
        if state.job_state is not JobState.READY_FOR_REVIEW:
            message = f"This is not possible while the job is {state.job_state}."
            raise JobStateConflictError(message=message)
        if request.sheet_source_number is None:
            return await anyio.to_thread.run_sync(self._doubtful_bars_to_judge, request, state)
        key = PartSheetKey(job_id=request.job_id, source_number=request.sheet_source_number)
        return await anyio.to_thread.run_sync(self._differing_bars_to_judge, request, state, key)

    def _doubtful_bars_to_judge(self, request: CheckRequest, state: ReviewState) -> BarsToJudge:
        to_check = SelectionToCheck(
            score=state.score, open_issues=state.open_issues, selection=request.selection
        )
        return BarsToJudge(
            job_id=request.job_id,
            review_state=state,
            to_check=to_check,
            bars=doubtful_bars_in_selection(to_check),
        )

    def _differing_bars_to_judge(
        self, request: CheckRequest, state: ReviewState, key: PartSheetKey
    ) -> BarsToJudge:
        differences = self._load_sheet_differences(key)
        to_check = SelectionToCheck(
            score=state.score,
            open_issues=differences.doubts.open_issues,
            selection=request.selection,
        )
        return BarsToJudge(
            job_id=request.job_id,
            review_state=state,
            to_check=to_check,
            bars=differing_bars_in_selection(to_check),
            sheet=differences.sheet,
        )

    def _load_sheet_differences(self, key: PartSheetKey) -> _SheetDifferences:
        with self._session_factory() as session:
            doubts = self._review_service.part_sheet_doubts(session=session, key=key)
            if doubts is None:
                message = "Choose which part this part sheet is first."
                raise JobStateConflictError(message=message)
            stored_hashes = PartSheetRepository(session=session).list_page_image_hashes(key)
        sheet = ComparedSheet(
            source_number=key.source_number,
            score=doubts.sheet.sheet_score,
            page_image_hashes=tuple(
                ContentHash(sha256_hex=sha256_hex) for sha256_hex in stored_hashes
            ),
        )
        return _SheetDifferences(doubts=doubts, sheet=sheet)

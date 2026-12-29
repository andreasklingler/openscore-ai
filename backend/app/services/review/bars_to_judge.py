"""Which bars of the user's selection a check or a comparison puts to the AI."""

from dataclasses import dataclass, field
from functools import partial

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
    told_bars_in_selection,
)
from app.domain.review.ai_solving.resolutions import DoubtfulBar, ToldFact
from app.domain.score.model.score import Score
from app.services.review.review_service import PartSheetDoubts, ReviewService, ReviewState
from app.storage.repositories.part_sheet_repository import PartSheetRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckDoubts:
    """Ask the AI about what the checks doubt."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetComparison:
    """Ask the AI about what a part sheet reads differently."""

    source_number: int


@dataclass(frozen=True, slots=True, kw_only=True)
class UserFact:
    """Something the user knows about the selected bars.

    Attributes:
        statement: The fact in the user's words. Left out of `repr`: it describes the sheet.
        same_as_bar_index: Set if the selected bars repeat the bars from this one on.
    """

    statement: str = field(repr=False)
    same_as_bar_index: int | None = None


type CheckBasis = CheckDoubts | SheetComparison | UserFact
"""What the AI is asked about; a `UserFact` asks about every note with the fact in mind."""


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckRequest:
    """The bars of a job the user selected, and what to ask about them."""

    job_id: JobId
    selection: BarSelection
    basis: CheckBasis = CheckDoubts()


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
        fact: Set when the user told the AI something.
    """

    job_id: JobId
    review_state: ReviewState
    to_check: SelectionToCheck
    bars: tuple[DoubtfulBar, ...]
    sheet: ComparedSheet | None = None
    fact: ToldFact | None = None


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
        """The selected bars the request's basis asks about.

        Raises:
            JobNotFoundError: If there is no job with the request's job id.
            JobStateConflictError: If the job is not `ready_for_review`, the part sheet is not
                matched to a part, or the bars the fact points at do not exist.
        """
        state = await self._review_service.get_review_state(request.job_id)
        if state.job_state is not JobState.READY_FOR_REVIEW:
            message = f"This is not possible while the job is {state.job_state}."
            raise JobStateConflictError(message=message)
        return await anyio.to_thread.run_sync(
            partial(self._bars_of_basis, request=request, state=state)
        )

    def _bars_of_basis(self, *, request: CheckRequest, state: ReviewState) -> BarsToJudge:
        match request.basis:
            case CheckDoubts():
                return self._doubtful_bars_to_judge(request=request, state=state)
            case SheetComparison(source_number=source_number):
                key = PartSheetKey(job_id=request.job_id, source_number=source_number)
                return self._differing_bars_to_judge(request=request, state=state, key=key)
            case UserFact() as fact:
                return self._told_bars_to_judge(request=request, state=state, fact=fact)

    def _doubtful_bars_to_judge(self, *, request: CheckRequest, state: ReviewState) -> BarsToJudge:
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
        self, *, request: CheckRequest, state: ReviewState, key: PartSheetKey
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

    def _told_bars_to_judge(
        self, *, request: CheckRequest, state: ReviewState, fact: UserFact
    ) -> BarsToJudge:
        told = _told_fact(state=state, selection=request.selection, fact=fact)
        to_check = SelectionToCheck(
            score=state.score, open_issues=state.open_issues, selection=request.selection
        )
        return BarsToJudge(
            job_id=request.job_id,
            review_state=state,
            to_check=to_check,
            bars=told_bars_in_selection(to_check),
            fact=told,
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


def _told_fact(*, state: ReviewState, selection: BarSelection, fact: UserFact) -> ToldFact:
    """The fact as the AI is told it, with the voices it is about."""
    selected_parts = state.score.parts
    if selection.part_ids:
        selected_parts = tuple(
            part for part in state.score.parts if part.element_id in selection.part_ids
        )
    voice_names = tuple(part.name for part in selected_parts)
    if fact.same_as_bar_index is None:
        return ToldFact(statement=fact.statement, voice_names=voice_names)
    return ToldFact(
        statement=fact.statement,
        voice_names=voice_names,
        repeat_offset=_repeat_offset(
            state=state, selection=selection, same_as_bar_index=fact.same_as_bar_index
        ),
    )


def _repeat_offset(*, state: ReviewState, selection: BarSelection, same_as_bar_index: int) -> int:
    """How far the repeated bars are from the selected ones; they have to be in the score."""
    first_bar_index = min(selection.measure_indices)
    if same_as_bar_index == first_bar_index:
        message = "Name other bars than the selected ones."
        raise JobStateConflictError(message=message)
    selected_length = max(selection.measure_indices) - first_bar_index + 1
    bar_count = len(state.score.parts[0].measures)
    if same_as_bar_index + selected_length > bar_count:
        message = f"The bars to repeat end after the last bar, bar {bar_count}."
        raise JobStateConflictError(message=message)
    return same_as_bar_index - first_bar_index

"""Check the bars the user selected: the AI judges what is doubtful and proposes changes.

A comparison is the same check, asked about the differences to a part sheet. It runs behind
the request on the app's event loop, one per job. Its proposals are saved bar by bar, so what
was judged stays if the check is cancelled or the app closes.
"""

import asyncio
import logging
from dataclasses import dataclass, replace
from enum import StrEnum

import anyio.to_thread
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings
from app.domain.jobs.job import JobId, JobStateConflictError
from app.domain.proposals.proposal import (
    ProposalState,
    is_still_current,
    proposals_from_resolutions,
    proposals_to_save,
)
from app.domain.proposals.selection import proposals_within
from app.domain.review.ai_solving.resolutions import DoubtfulBar
from app.domain.score.model.score import Score
from app.llm.calls.client import LlmClient
from app.services.reading.arrangement.job_transcription_progress import (
    ModelTokenLimit,
    OwnLimitTokenBudget,
)
from app.services.review.ai_solving import (
    AiSolver,
    SheetPictures,
    SolvingRequest,
    SolvingResult,
    ai_solving_settings_from_app_settings,
)
from app.services.review.bars_to_judge import BarFinder, BarsToJudge, CheckRequest, ComparedSheet
from app.services.review.review_service import ReviewService, ReviewState
from app.storage.engine.file_store import FileStore
from app.storage.repositories.ai_resolution_repository import AiResolutionRepository
from app.storage.repositories.job_repository import JobRepository
from app.storage.repositories.proposal_repository import ProposalRepository

# What judging one bar used in the first real run; used until a job has calls of its own.
TYPICAL_INPUT_TOKENS_PER_BAR = 2000
TYPICAL_OUTPUT_TOKENS_PER_BAR = 600

logger = logging.getLogger(__name__)


class CheckState(StrEnum):
    """How far a check is."""

    RUNNING = "running"
    FINISHED = "finished"
    CANCELLED = "cancelled"
    FAILED = "failed"


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckProgress:
    """What the progress line says.

    Attributes:
        state: Running, or how it ended.
        bar_count: The selected bars with a doubt, or with a difference to the sheet.
        judged_count: Bars the AI answered.
        unjudged_count: Bars the AI could not answer.
    """

    state: CheckState
    bar_count: int
    judged_count: int = 0
    unjudged_count: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckEstimate:
    """What a check would do, shown before it starts.

    Attributes:
        bar_count: The selected bars with a doubt, or with a difference to the sheet.
        cost_usd: None if the model has no price.
        is_ai_enabled: Whether the settings allow the AI to judge bars.
    """

    bar_count: int
    cost_usd: float | None
    is_ai_enabled: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class SelectionCheckDependencies:
    """What a check needs to reach the score, the database and the AI."""

    session_factory: sessionmaker[Session]
    file_store: FileStore
    review_service: ReviewService
    settings: AppSettings
    llm_client: LlmClient


@dataclass(kw_only=True)
class _Run:
    progress: CheckProgress
    task: asyncio.Task[None] | None = None


class SelectionCheckService:
    """Estimate, start and cancel checks. Use it from the event loop only."""

    def __init__(self, *, dependencies: SelectionCheckDependencies) -> None:
        """Use the given database, review service, settings and AI client."""
        self._session_factory = dependencies.session_factory
        self._file_store = dependencies.file_store
        self._review_service = dependencies.review_service
        self._bar_finder = BarFinder(
            session_factory=dependencies.session_factory,
            review_service=dependencies.review_service,
        )
        self._settings = dependencies.settings
        self._llm_client = dependencies.llm_client
        self._runs: dict[JobId, _Run] = {}

    async def estimate(self, request: CheckRequest) -> CheckEstimate:
        """How many bars the AI would judge and about what that costs.

        Raises:
            JobNotFoundError: If there is no job with the request's job id.
            JobStateConflictError: If the job is not `ready_for_review`, or the part sheet is
                not matched to a part.
        """
        bars = (await self._bar_finder.find(request)).bars
        cost_usd = await anyio.to_thread.run_sync(self._estimated_cost, request.job_id, len(bars))
        return CheckEstimate(
            bar_count=len(bars),
            cost_usd=cost_usd,
            is_ai_enabled=self._settings.review_ai_solving_enabled,
        )

    async def start(self, request: CheckRequest) -> CheckProgress:
        """Start judging the selection behind the request.

        Raises:
            JobNotFoundError: If there is no job with the request's job id.
            JobStateConflictError: If the job is not `ready_for_review`, a check of it already
                runs, the score is still being checked, the part sheet is not matched to a part, or
                the AI is switched off.
        """
        if not self._settings.review_ai_solving_enabled:
            message = "Checks by the AI are switched off."
            raise JobStateConflictError(message=message)
        to_judge = await self._bar_finder.find(request)
        state = to_judge.review_state
        if state.is_rechecking:
            # Until the check of the score ends, it offers fewer doubts and no fixes.
            message = "The score is still being checked; try again in a moment."
            raise JobStateConflictError(message=message)
        await anyio.to_thread.run_sync(self._drop_stale_proposals, request.job_id, state.score)
        # Nothing is awaited from here on, so two checks cannot start and each has its task.
        self._require_no_running_check(request.job_id)
        progress = CheckProgress(state=CheckState.RUNNING, bar_count=len(to_judge.bars))
        run = _Run(progress=progress)
        self._runs[request.job_id] = run
        run.task = asyncio.create_task(self._run_check(run=run, to_judge=to_judge))
        return run.progress

    def progress(self, job_id: JobId) -> CheckProgress | None:
        """The job's running or last check since the app started."""
        run = self._runs.get(job_id)
        return None if run is None else run.progress

    def cancel(self, job_id: JobId) -> None:
        """Stop the job's check; what the AI proposed so far stays."""
        run = self._runs.get(job_id)
        if run is None or run.task is None or run.progress.state is not CheckState.RUNNING:
            return
        run.task.cancel()
        run.progress = replace(run.progress, state=CheckState.CANCELLED)

    def _require_no_running_check(self, job_id: JobId) -> None:
        progress = self.progress(job_id)
        if progress is not None and progress.state is CheckState.RUNNING:
            message = "A check of this piece is already running."
            raise JobStateConflictError(message=message)

    def _estimated_cost(self, job_id: JobId, bar_count: int) -> float | None:
        price = self._settings.llm_model_prices.get(self._settings.transcription_model)
        if price is None:
            return None
        with self._session_factory() as session:
            calls = AiResolutionRepository(session=session).list_call_tokens(job_id)
        input_tokens = TYPICAL_INPUT_TOKENS_PER_BAR
        output_tokens = TYPICAL_OUTPUT_TOKENS_PER_BAR
        if calls:
            input_tokens = sum(call.input_tokens for call in calls) // len(calls)
            output_tokens = sum(call.output_tokens for call in calls) // len(calls)
        return bar_count * price.cost_usd(input_tokens=input_tokens, output_tokens=output_tokens)

    def _page_images(self, job_id: JobId, state: ReviewState) -> dict[int, bytes]:
        page_numbers = {
            measure.provenance.page_number
            for part in state.score.parts
            for measure in part.measures
        }
        return {
            page_number: self._review_service.load_page_image(
                job_id=job_id, page_number=page_number
            )
            for page_number in page_numbers - state.missing_page_numbers
        }

    def _sheet_pictures(self, sheet: ComparedSheet) -> SheetPictures:
        return SheetPictures(
            source_number=sheet.source_number,
            score=sheet.score,
            page_images={
                page_number: self._file_store.load_page_image(image_hash=image_hash)
                for page_number, image_hash in enumerate(sheet.page_image_hashes, start=1)
            },
        )

    async def _run_check(self, *, run: _Run, to_judge: BarsToJudge) -> None:
        try:
            await self._judge_bars(run=run, to_judge=to_judge)
        # Whatever went wrong, the progress line has to end. Only the type is logged:
        # messages may contain sheet contents.
        except Exception as error:  # noqa: BLE001 - see the comment above
            logger.error("Check of job %s failed: %s", to_judge.job_id, type(error).__name__)
            run.progress = replace(run.progress, state=CheckState.FAILED)
            return
        run.progress = replace(run.progress, state=CheckState.FINISHED)

    async def _judge_bars(self, *, run: _Run, to_judge: BarsToJudge) -> None:
        settings = ai_solving_settings_from_app_settings(settings=self._settings)
        solver = AiSolver(client=self._llm_client, settings=settings)
        page_images = await anyio.to_thread.run_sync(
            self._page_images, to_judge.job_id, to_judge.review_state
        )
        sheet_pictures = None
        if to_judge.sheet is not None:
            sheet_pictures = await anyio.to_thread.run_sync(self._sheet_pictures, to_judge.sheet)
        budget = OwnLimitTokenBudget(
            job_id=to_judge.job_id,
            session_factory=self._session_factory,
            model_limit=ModelTokenLimit(
                model=self._settings.transcription_model,
                token_limit=self._settings.sheet_token_limit,
            ),
        )
        free_slots = asyncio.Semaphore(settings.parallel_bars)

        async def judge(bar: DoubtfulBar) -> None:
            async with free_slots:
                solving = await solver.solve(
                    SolvingRequest(
                        job_id=to_judge.job_id,
                        score=to_judge.review_state.score,
                        open_issues=to_judge.to_check.open_issues,
                        page_images=page_images,
                        budget=budget,
                        sheet=sheet_pictures,
                        fact=to_judge.fact,
                        bars=(bar,),
                    )
                )
                await anyio.to_thread.run_sync(self._save, to_judge, solving)
                _count_bar(run=run, is_judged=bool(solving.calls))

        # A task group cancels the other bars if one fails or the check is cancelled.
        async with asyncio.TaskGroup() as tasks:
            for bar in to_judge.bars:
                tasks.create_task(judge(bar))

    def _save(self, to_judge: BarsToJudge, solving: SolvingResult) -> None:
        """Keep one bar's proposals and record its AI calls."""
        job_id = to_judge.job_id
        proposals = proposals_within(
            to_check=to_judge.to_check,
            proposals=proposals_from_resolutions(
                score=to_judge.review_state.score, resolutions=solving.resolutions
            ),
        )
        with self._session_factory() as session:
            # A write first: it locks the database, and fails if the job was deleted.
            JobRepository(session=session).add_tokens_used(job_id=job_id, tokens=0)
            AiResolutionRepository(session=session).add_resolutions(
                job_id=job_id, resolutions=(), calls=solving.calls
            )
            repository = ProposalRepository(session=session)
            rejected = tuple(
                stored.proposal
                for stored in repository.list_proposals(job_id)
                if stored.state is ProposalState.REJECTED
            )
            repository.add_open(
                job_id=job_id,
                proposals=proposals_to_save(proposals=proposals, rejected=rejected),
            )
            session.commit()

    def _drop_stale_proposals(self, job_id: JobId, score: Score) -> None:
        """A new check starts without the proposals whose bar changed since."""
        with self._session_factory() as session:
            repository = ProposalRepository(session=session)
            for stored in repository.list_proposals(job_id):
                if not is_still_current(score=score, proposal=stored.proposal):
                    repository.set_state(
                        proposal_id=stored.proposal_id, state=ProposalState.DROPPED
                    )
            session.commit()


def _count_bar(*, run: _Run, is_judged: bool) -> None:
    progress = run.progress
    if is_judged:
        run.progress = replace(progress, judged_count=progress.judged_count + 1)
    else:
        run.progress = replace(progress, unjudged_count=progress.unjudged_count + 1)

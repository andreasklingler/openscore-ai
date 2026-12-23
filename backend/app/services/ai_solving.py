"""Let the AI settle the doubts of a new reading, bar by bar, before the user reviews it."""

import asyncio
import logging
from collections.abc import Mapping
from dataclasses import dataclass, field

from app.core.config import AppSettings
from app.domain.jobs.job import JobId
from app.domain.review.ai_solving.choosing import resolutions_from_verdicts
from app.domain.review.ai_solving.doubts import doubtful_bars
from app.domain.review.ai_solving.resolutions import (
    AiCall,
    DoubtfulBar,
    Resolution,
    Verdict,
)
from app.domain.review.harmony.harmony_check import find_harmony_findings
from app.domain.review.issues import ReviewIssue
from app.domain.score.provenance import BoundingBox, bounding_box_around
from app.domain.score.score import Score
from app.imaging.bar_crop import bar_image_png
from app.llm.client import LlmClient
from app.llm.reasoning_effort import reasoning_effort_from_setting
from app.llm.review.bar_text import bar_question_text
from app.llm.review.conversion import verdicts_from_output
from app.llm.review.stage import BarReviewRequest, BarReviewSettings, run_bar_review
from app.llm.sheet_budget import SheetBudget

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class AiSolvingSettings:
    """How doubts are solved.

    Attributes:
        review: The model and limits of judging one bar.
        max_cases: The most cases left to the user.
        parallel_bars: Bars judged at once.
    """

    review: BarReviewSettings
    max_cases: int
    parallel_bars: int


@dataclass(frozen=True, slots=True, kw_only=True)
class SolvingRequest:
    """A new reading to solve.

    Attributes:
        job_id: The job.
        score: The reading with its automatic corrections.
        open_issues: What the checks say about it.
        page_images: The PNG of each page in the score. Left out of `repr`: sheet contents.
        budget: The sheet's token budget.
    """

    job_id: JobId
    score: Score
    open_issues: tuple[ReviewIssue, ...]
    page_images: Mapping[int, bytes] = field(repr=False)
    budget: SheetBudget


@dataclass(frozen=True, slots=True, kw_only=True)
class SolvingResult:
    """What solving produced.

    Attributes:
        resolutions: What the review does with each judged doubt.
        calls: Where each answer came from: provider, model, prompt version and tokens.
    """

    resolutions: tuple[Resolution, ...] = ()
    calls: tuple[AiCall, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class _JudgedBar:
    verdicts: tuple[Verdict, ...]
    call: AiCall


@dataclass(frozen=True, slots=True, kw_only=True)
class _BarOnPage:
    """Where a bar is: the box around it in every part on its page."""

    page_number: int
    box: BoundingBox


def ai_solving_settings_from_app_settings(*, settings: AppSettings) -> AiSolvingSettings:
    """Pick the solving settings out of the application settings."""
    return AiSolvingSettings(
        review=BarReviewSettings(
            model=settings.transcription_model,
            temperature=settings.transcription_temperature,
            reasoning_effort=reasoning_effort_from_setting(
                setting=settings.review_ai_reasoning_effort
            ),
            max_output_tokens=settings.transcription_max_output_tokens,
            timeout_seconds=settings.transcription_timeout_seconds,
            max_attempts=settings.transcription_max_attempts,
            retry_base_delay_seconds=settings.transcription_retry_base_delay_seconds,
        ),
        max_cases=settings.review_ai_max_cases,
        parallel_bars=settings.review_ai_parallel_bars,
    )


class AiSolver:
    """Asks the AI about every doubtful bar and decides what stays a case."""

    def __init__(self, *, client: LlmClient, settings: AiSolvingSettings) -> None:
        """Ask `client`, with `settings`."""
        self._client = client
        self._settings = settings

    async def solve(self, request: SolvingRequest) -> SolvingResult:
        """Judge the doubtful bars. A bar the AI can't answer keeps its issues as they are."""
        bars = doubtful_bars(
            score=request.score,
            issues=request.open_issues,
            findings=find_harmony_findings(request.score),
        )
        free_slots = asyncio.Semaphore(self._settings.parallel_bars)

        async def judge(bar: DoubtfulBar) -> _JudgedBar | None:
            async with free_slots:
                return await self._judge_bar(bar=bar, request=request)

        answers = await asyncio.gather(*(judge(bar) for bar in bars))
        judged_bars = tuple(answer for answer in answers if answer is not None)
        verdicts = tuple(verdict for judged in judged_bars for verdict in judged.verdicts)
        judged_issue_ids = {
            verdict.doubt.issue.issue_id for verdict in verdicts if verdict.doubt.issue is not None
        }
        other_case_count = sum(
            not issue.is_handled_automatically and issue.issue_id not in judged_issue_ids
            for issue in request.open_issues
        )
        logger.info(
            "Job %s: the AI judged %d doubts in %d bars", request.job_id, len(verdicts), len(bars)
        )
        resolutions = resolutions_from_verdicts(
            verdicts=verdicts,
            max_cases=self._settings.max_cases,
            other_case_count=other_case_count,
        )
        return SolvingResult(
            resolutions=resolutions, calls=tuple(judged.call for judged in judged_bars)
        )

    async def _judge_bar(self, *, bar: DoubtfulBar, request: SolvingRequest) -> _JudgedBar | None:
        """Ask about one bar. A bar that fails loses only its own answer."""
        try:
            return await self._ask_about_bar(bar=bar, request=request)
        # Catching everything keeps the answers already paid for. Only the error type is
        # logged: messages and tracebacks may contain sheet contents.
        except Exception as error:  # noqa: BLE001 - see the comment above
            logger.warning(
                "Bar not judged job_id=%s error=%s", request.job_id, type(error).__name__
            )
            return None

    async def _ask_about_bar(
        self, *, bar: DoubtfulBar, request: SolvingRequest
    ) -> _JudgedBar | None:
        place = _place_of_bar(score=request.score, measure_index=bar.measure_index)
        if place is None or place.page_number not in request.page_images:
            return None
        review_request = BarReviewRequest(
            job_id=request.job_id,
            page_number=place.page_number,
            question=bar_question_text(score=request.score, bar=bar),
            bar_image_png=bar_image_png(
                page_png=request.page_images[place.page_number], box=place.box
            ),
            settings=self._settings.review,
            budget=request.budget,
        )
        answer = await run_bar_review(request=review_request, client=self._client)
        verdicts = verdicts_from_output(output=answer.output, bar=bar, score=request.score)
        call = AiCall(
            provider=answer.provenance.provider.value,
            model=answer.provenance.model,
            prompt_version=answer.provenance.prompt_version,
            answered_at=answer.provenance.timestamp,
            input_tokens=answer.provenance.input_tokens,
            output_tokens=answer.provenance.output_tokens,
        )
        return _JudgedBar(verdicts=verdicts, call=call)


def _place_of_bar(*, score: Score, measure_index: int) -> _BarOnPage | None:
    provenances = [part.measures[measure_index].provenance for part in score.parts]
    page_number = provenances[0].page_number
    boxes = [
        provenance.bounding_box
        for provenance in provenances
        if provenance.page_number == page_number
    ]
    return _BarOnPage(page_number=page_number, box=bounding_box_around(boxes))

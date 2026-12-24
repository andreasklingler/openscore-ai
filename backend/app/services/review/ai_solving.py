"""Let the AI settle doubts bar by bar: of a new reading, or of a part sheet matched later."""

import asyncio
import logging
from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.job import (
    JobId,
)
from app.domain.part_sheets.bar_places import (
    sheet_bar_box,
)
from app.domain.review.ai_solving.choosing import (
    resolutions_from_sheet_verdicts,
    resolutions_from_verdicts,
)
from app.domain.review.ai_solving.doubts import (
    doubtful_bars,
)
from app.domain.review.ai_solving.resolutions import (
    AiCall,
    DoubtfulBar,
    Resolution,
    Verdict,
)
from app.domain.review.ai_solving.second_round import (
    RoundResults,
    resolutions_after_second_round,
    second_round,
)
from app.domain.review.harmony.harmony_check import (
    find_harmony_findings,
)
from app.domain.review.model.issues import (
    PartSheetPlace,
    ReviewIssue,
)
from app.domain.score.basics.provenance import (
    BoundingBox,
    bounding_box_around,
)
from app.domain.score.model.score import (
    Score,
)
from app.imaging.notes.bar_crop import (
    bar_image_png,
    stacked_png,
)
from app.llm.calls.client import (
    LlmClient,
)
from app.llm.calls.reasoning_effort import (
    reasoning_effort_from_setting,
)
from app.llm.calls.sheet_budget import (
    SheetBudget,
)
from app.llm.review.bar_text import (
    bar_question_text,
)
from app.llm.review.conversion import (
    verdicts_from_output,
)
from app.llm.review.stage import (
    PART_SHEET_REVIEW_PROMPT_VERSION,
    REVIEW_PROMPT_VERSION,
    BarReviewRequest,
    BarReviewSettings,
    run_bar_review,
)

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
class SheetPictures:
    """The part sheet whose differences are to be judged.

    Attributes:
        source_number: The sheet's number within the job.
        score: What was read from it, to find its bars.
        page_images: The PNG of each of its pages. Left out of `repr`: sheet contents.
    """

    source_number: int
    score: Score = field(repr=False)
    page_images: Mapping[int, bytes] = field(repr=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class SolvingRequest:
    """A score with doubts to solve.

    Attributes:
        job_id: The job.
        score: The reading with its automatic corrections.
        open_issues: What the checks say about it.
        page_images: The PNG of each page in the score. Left out of `repr`: sheet contents.
        budget: The sheet's token budget.
        sheet: Set when the open issues are differences to this part sheet. Only they are
            judged then, and changed only when the AI is sure.
    """

    job_id: JobId
    score: Score
    open_issues: tuple[ReviewIssue, ...]
    page_images: Mapping[int, bytes] = field(repr=False)
    budget: SheetBudget
    sheet: SheetPictures | None = None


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


type _SheetPlaces = Mapping[int, tuple[PartSheetPlace, ...]]
"""The part sheet places of each bar, by measure index."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _BarQuestion:
    bar: DoubtfulBar
    sheet_places: tuple[PartSheetPlace, ...]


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
        """Judge the doubtful bars, then check the changed ones once more.

        A bar the AI can't answer keeps its issues as they are.
        """
        findings = find_harmony_findings(request.score) if request.sheet is None else ()
        bars = doubtful_bars(score=request.score, issues=request.open_issues, findings=findings)
        sheet_places = _sheet_places(bars)
        first = await self._judge_bars(bars=bars, request=request, sheet_places=sheet_places)
        resolutions = self._resolutions(
            verdicts=tuple(verdict for judged in first for verdict in judged.verdicts),
            request=request,
        )
        again = second_round(score=request.score, resolutions=resolutions)
        second = await self._judge_bars(
            bars=again.bars,
            request=replace(request, score=again.score),
            sheet_places=sheet_places,
        )
        logger.info(
            "Job %s: the AI judged %d bars, and %d of them again",
            request.job_id,
            len(bars),
            len(again.bars),
        )
        results = RoundResults(
            score_as_read=request.score,
            score_after_first=again.score,
            first=resolutions,
            second=tuple(verdict for judged in second for verdict in judged.verdicts),
            sheet_source_number=None if request.sheet is None else request.sheet.source_number,
        )
        return SolvingResult(
            resolutions=resolutions_after_second_round(results),
            calls=tuple(judged.call for judged in (*first, *second)),
        )

    def _resolutions(
        self, *, verdicts: tuple[Verdict, ...], request: SolvingRequest
    ) -> tuple[Resolution, ...]:
        if request.sheet is not None:
            return resolutions_from_sheet_verdicts(
                verdicts=verdicts, sheet_source_number=request.sheet.source_number
            )
        judged_issue_ids = {
            verdict.doubt.issue.issue_id for verdict in verdicts if verdict.doubt.issue is not None
        }
        other_case_count = sum(
            not issue.is_handled_automatically and issue.issue_id not in judged_issue_ids
            for issue in request.open_issues
        )
        return resolutions_from_verdicts(
            verdicts=verdicts,
            max_cases=self._settings.max_cases,
            other_case_count=other_case_count,
        )

    async def _judge_bars(
        self,
        *,
        bars: tuple[DoubtfulBar, ...],
        request: SolvingRequest,
        sheet_places: _SheetPlaces,
    ) -> tuple[_JudgedBar, ...]:
        free_slots = asyncio.Semaphore(self._settings.parallel_bars)

        async def judge(bar: DoubtfulBar) -> _JudgedBar | None:
            async with free_slots:
                places = sheet_places.get(bar.measure_index, ())
                return await self._judge_bar(
                    question=_BarQuestion(bar=bar, sheet_places=places), request=request
                )

        answers = await asyncio.gather(*(judge(bar) for bar in bars))
        return tuple(answer for answer in answers if answer is not None)

    async def _judge_bar(
        self, *, question: _BarQuestion, request: SolvingRequest
    ) -> _JudgedBar | None:
        """Ask about one bar. A bar that fails loses only its own answer."""
        try:
            return await self._ask_about_bar(question=question, request=request)
        # Catching everything keeps the answers already paid for. Only the error type is
        # logged: messages and tracebacks may contain sheet contents.
        except Exception as error:  # noqa: BLE001 - see the comment above
            logger.warning(
                "Bar not judged job_id=%s error=%s", request.job_id, type(error).__name__
            )
            return None

    async def _ask_about_bar(
        self, *, question: _BarQuestion, request: SolvingRequest
    ) -> _JudgedBar | None:
        bar = question.bar
        place = _place_of_bar(score=request.score, measure_index=bar.measure_index)
        if place is None or place.page_number not in request.page_images:
            return None
        review_request = BarReviewRequest(
            job_id=request.job_id,
            page_number=place.page_number,
            question=bar_question_text(score=request.score, bar=bar),
            bar_image_png=_picture_of_bar(
                sheet_places=question.sheet_places, place=place, request=request
            ),
            settings=self._settings.review,
            budget=request.budget,
            prompt_version=(
                REVIEW_PROMPT_VERSION if request.sheet is None else PART_SHEET_REVIEW_PROMPT_VERSION
            ),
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


def _sheet_places(bars: tuple[DoubtfulBar, ...]) -> _SheetPlaces:
    """Where each bar's doubts point on the part sheet, also for asking about the bar again."""
    return {
        bar.measure_index: tuple(
            doubt.issue.part_sheet_place
            for doubt in bar.doubts
            if doubt.issue is not None and doubt.issue.part_sheet_place is not None
        )
        for bar in bars
    }


def _picture_of_bar(
    *, sheet_places: tuple[PartSheetPlace, ...], place: _BarOnPage, request: SolvingRequest
) -> bytes:
    """The bar on the score's page, followed by the part sheet's bars the doubts point at."""
    score_picture = bar_image_png(page_png=request.page_images[place.page_number], box=place.box)
    sheet = request.sheet
    if sheet is None:
        return score_picture
    # A dict keeps the order and shows each bar of the sheet once.
    sheet_bars: dict[tuple[int, BoundingBox], None] = {}
    for sheet_place in sheet_places:
        if sheet_place.page_number in sheet.page_images:
            box = sheet_bar_box(sheet_score=sheet.score, place=sheet_place)
            sheet_bars[sheet_place.page_number, box] = None
    sheet_pictures = [
        bar_image_png(page_png=sheet.page_images[page_number], box=box)
        for page_number, box in sheet_bars
    ]
    return stacked_png(pictures=[score_picture, *sheet_pictures])


def _place_of_bar(*, score: Score, measure_index: int) -> _BarOnPage | None:
    provenances = [part.measures[measure_index].provenance for part in score.parts]
    page_number = provenances[0].page_number
    boxes = [
        provenance.bounding_box
        for provenance in provenances
        if provenance.page_number == page_number
    ]
    return _BarOnPage(page_number=page_number, box=bounding_box_around(boxes))

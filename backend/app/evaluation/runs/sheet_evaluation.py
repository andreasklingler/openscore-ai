"""Evaluate one sheet: read it with the app's own code and compare it with its answer key.

Steps per sheet (docs/spec/modules/evaluation.md#flow):

1. Read the answer key. A missing or rejected key skips the sheet, before any AI call.
2. Prepare the pages from `sheet.pdf`, as the worker does.
3. Read the pages with `transcribe_whole_sheet`, reusing stored AI results.
4. Assemble the score, run the rule checks and the note head check and compare it with its
   part sheets, if it has any. Compare the score with the answer key part by part, with what
   each check flags, and check the part mapping.

A sheet the app could not read fails with the job failure reason the worker would give it.
"""

import logging
import uuid
from dataclasses import dataclass
from typing import assert_never

from app.core.config import AppSettings
from app.domain.comparison.compared_score import ComparedScore, compared_score_from_score
from app.domain.comparison.event_counts import ScoreComparison
from app.domain.comparison.flagged_elements import SourcedIssues, flagged_elements
from app.domain.comparison.flags import FlagSource
from app.domain.comparison.part_mapping_comparison import (
    PartMappingComparison,
    compare_part_mapping,
    compared_systems_from_score,
)
from app.domain.comparison.score_comparison import compare_scores
from app.domain.comparison.singer_lines import compared_score_per_singer, compared_scores_per_singer
from app.domain.jobs.job import JobFailureReason, JobId
from app.domain.jobs.uploads import PdfUnreadableError
from app.domain.review.model.issues.review_issue import ReviewIssue
from app.domain.review.rule_checks.layer.rule_check_layer import RuleCheckLayer
from app.domain.score.model.score import Score
from app.domain.sheet.pages import FailedPage
from app.evaluation.answers.answer_key import InvalidAnswerKeyError, compared_score_from_answer_key
from app.evaluation.answers.evaluation_set import EvaluationSheet
from app.evaluation.answers.survey_answer_key import survey_expectation_from_answer_key
from app.evaluation.runs.part_sheet_evaluation import PartSheetEvaluator, PartSheetFindings
from app.evaluation.runs.survey_evaluation import SurveyedSheet, SurveyEvaluator
from app.llm.calls.sheet_budget import InMemorySheetBudget
from app.llm.transcription.notes.settings import transcription_settings_from_app_settings
from app.services.checking.check_settings import (
    note_head_check_settings_from_app_settings,
    rule_check_settings_from_app_settings,
)
from app.services.common.page_preparation import page_images_from_pdf
from app.services.reading.arrangement.sheet_arrangement import (
    SheetKnowledge,
    converted_pages,
    part_assignment_for_pages,
    score_from_read_pages,
)
from app.services.reading.pages.page_layout_finding import find_page_layout
from app.services.reading.transcription.page_note_head_check import PageNoteHeadCheck
from app.services.reading.transcription.sheet_transcription import SheetTranscriptionService
from app.services.reading.transcription.transcription_types import (
    PageReadingCost,
    SheetPage,
    SheetReadability,
    SheetTranscriptionRequest,
    SheetTranscriptionResult,
    sheet_readability_of_pages,
)

logger = logging.getLogger(__name__)

NO_TOKENS = 0
"""Tokens of a sheet that made no AI call, e.g. one whose PDF could not be read."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedSheet:
    """A sheet the app read and assembled, compared with its answer key.

    Attributes:
        sheet_name: The sheet's folder name.
        comparison: The counts of the comparison, per part and in total.
        part_mapping: The systems where every part is mapped to the right staff.
        flagged_issue_count: Issues the rule checks raised on the assembled score.
        tokens_used: Tokens of new AI calls; stored results cost nothing.
        page_costs: Tokens and duration of each page's AI answer, stored or new.
    """

    sheet_name: str
    comparison: ScoreComparison
    part_mapping: PartMappingComparison
    flagged_issue_count: int
    tokens_used: int
    # Empty by default, the cost of a sheet that read no page; every reading site passes it.
    page_costs: tuple[PageReadingCost, ...] = ()
    corrected_bar_count: int = 0
    """Voices of bars the app corrects before the review, as it does in a job."""
    survey: SurveyedSheet | None = None
    """The sheet survey compared with the answer key; None if not run or failed."""
    part_sheet_count: int = 0
    """Part sheets that were compared with the score."""
    unused_part_sheet_count: int = 0
    """Part sheets that could not be read or matched to a part."""


@dataclass(frozen=True, slots=True, kw_only=True)
class FailedSheet:
    """A sheet the app could not read. It counts as if every answer-key event were missed.

    Attributes:
        sheet_name: The sheet's folder name.
        failure_reason: The reason the worker would fail its job with.
        answer_key_event_count: Events in the answer key, all counted as errors.
        tokens_used: Tokens of new AI calls; stored results cost nothing.
        page_costs: Tokens and duration of each page's AI answer, stored or new; empty when
            no page was read.
    """

    sheet_name: str
    failure_reason: JobFailureReason
    answer_key_event_count: int
    tokens_used: int
    # Empty by default, the cost of a sheet that read no page; every reading site passes it.
    page_costs: tuple[PageReadingCost, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class SkippedSheet:
    """A sheet left out of the run, because its files are missing or its answer key is rejected.

    Attributes:
        sheet_name: The sheet's folder name.
        problem: What is wrong, for the error line of the run.
    """

    sheet_name: str
    problem: str


type SheetOutcome = ComparedSheet | FailedSheet | SkippedSheet


@dataclass(frozen=True, slots=True, kw_only=True)
class _ReadSheet:
    """A sheet with its prepared pages and what was read from them."""

    sheet: EvaluationSheet
    pages: tuple[SheetPage, ...]
    result: SheetTranscriptionResult


@dataclass(frozen=True, slots=True, kw_only=True)
class _IssuesFound:
    """The issues every kind of check found on one sheet."""

    rule_check_issues: tuple[ReviewIssue, ...]
    part_sheets: PartSheetFindings
    by_source: tuple[SourcedIssues, ...]


class SheetEvaluator:
    """Evaluates sheets with the same settings and reading code as the app."""

    def __init__(
        self,
        *,
        sheet_transcription: SheetTranscriptionService,
        settings: AppSettings,
        survey_evaluator: SurveyEvaluator,
    ) -> None:
        """Read and survey sheets as the app does, using the app's `settings`."""
        self._sheet_transcription = sheet_transcription
        self._settings = settings
        self._survey_evaluator = survey_evaluator
        self._part_sheet_evaluator = PartSheetEvaluator(
            sheet_transcription=sheet_transcription, settings=settings
        )

    async def evaluate_sheet(self, sheet: EvaluationSheet) -> SheetOutcome:
        """Read the sheet and compare it with its answer key.

        The answer key is read first, so a sheet that is skipped costs no AI call.
        """
        missing_files_problem = _missing_files_problem(sheet)
        if missing_files_problem is not None:
            return SkippedSheet(sheet_name=sheet.name, problem=missing_files_problem)
        try:
            answer_key = _read_answer_key(sheet)
        except InvalidAnswerKeyError as error:
            return SkippedSheet(sheet_name=sheet.name, problem=error.message)
        pdf_bytes = sheet.sheet_path.read_bytes()
        try:
            sheet_pages = self._prepare_pages(pdf_bytes)
        except PdfUnreadableError:
            logger.info("Sheet %s failed: the PDF cannot be read", sheet.name)
            return FailedSheet(
                sheet_name=sheet.name,
                failure_reason=JobFailureReason.PDF_UNREADABLE,
                answer_key_event_count=compared_score_per_singer(answer_key).event_count(),
                tokens_used=NO_TOKENS,
                page_costs=(),
            )
        result = await self._transcribe_pages(sheet_pages)
        return await self._outcome_of_transcription(
            read_sheet=_ReadSheet(sheet=sheet, pages=sheet_pages, result=result),
            answer_key=answer_key,
        )

    def _prepare_pages(self, pdf_bytes: bytes) -> tuple[SheetPage, ...]:
        """Prepare the pages as the worker does, so the stored results of the app match."""
        page_images = page_images_from_pdf(pdf_bytes=pdf_bytes, settings=self._settings)
        return tuple(
            SheetPage(
                page_number=page_image.page_number,
                png_bytes=page_image.png_bytes,
                page_layout=find_page_layout(page_image),
            )
            for page_image in page_images
        )

    async def _transcribe_pages(
        self, sheet_pages: tuple[SheetPage, ...]
    ) -> SheetTranscriptionResult:
        """Read the pages with a fresh sheet budget and a fresh job id, used only in logs."""
        request = SheetTranscriptionRequest(
            job_id=JobId(uuid.uuid4()),
            pages=sheet_pages,
            settings=transcription_settings_from_app_settings(settings=self._settings),
            budget=InMemorySheetBudget(
                token_limit=self._settings.sheet_token_limit, tokens_already_used=NO_TOKENS
            ),
            parallel_pages=self._settings.transcription_parallel_pages,
        )
        return await self._sheet_transcription.transcribe_whole_sheet(request=request)

    async def _outcome_of_transcription(
        self, *, read_sheet: _ReadSheet, answer_key: ComparedScore
    ) -> SheetOutcome:
        """Compare a readable sheet, or fail it with the reason the worker would give."""
        sheet, result = read_sheet.sheet, read_sheet.result
        readability = sheet_readability_of_pages(converted_pages(result.pages))
        match readability:
            case SheetReadability.READABLE:
                return await self._compared_sheet(read_sheet=read_sheet, answer_key=answer_key)
            case SheetReadability.ALL_PAGES_FAILED:
                failure_reason = JobFailureReason.ALL_PAGES_FAILED
            case SheetReadability.NO_MUSIC_FOUND:
                failure_reason = JobFailureReason.NO_MUSIC_FOUND
            case _:
                assert_never(readability)
        logger.info("Sheet %s failed: %s", sheet.name, failure_reason)
        return FailedSheet(
            sheet_name=sheet.name,
            failure_reason=failure_reason,
            answer_key_event_count=compared_score_per_singer(answer_key).event_count(),
            tokens_used=result.tokens_used,
            page_costs=result.page_costs,
        )

    async def _issues_found(self, *, score: Score, read_sheet: _ReadSheet) -> _IssuesFound:
        """Run every kind of check the app runs on the assembled score."""
        rule_check_issues = await self._rule_check_issues(score=score, read_sheet=read_sheet)
        note_head_issues = await self._note_head_issues(score=score, pages=read_sheet.pages)
        part_sheets = await self._part_sheet_evaluator.findings(sheet=read_sheet.sheet, score=score)
        by_source = (
            SourcedIssues(source=FlagSource.RULE_CHECK, issues=rule_check_issues),
            SourcedIssues(source=FlagSource.NOTE_HEAD_CHECK, issues=note_head_issues),
            SourcedIssues(source=FlagSource.PART_SHEET, issues=part_sheets.issues),
        )
        return _IssuesFound(
            rule_check_issues=rule_check_issues, part_sheets=part_sheets, by_source=by_source
        )

    async def _compared_sheet(
        self, *, read_sheet: _ReadSheet, answer_key: ComparedScore
    ) -> ComparedSheet:
        """Assemble the pages, compare the score, check the part mapping and count issues."""
        sheet, result = read_sheet.sheet, read_sheet.result
        # As in the app, so the comparison shows what the user gets.
        pre_correction = score_from_read_pages(
            result.pages,
            part_assignment=part_assignment_for_pages(result.pages),
            knowledge=SheetKnowledge(),
        )
        score = pre_correction.score
        found = await self._issues_found(score=score, read_sheet=read_sheet)
        rule_check_issues, part_sheets = found.rule_check_issues, found.part_sheets
        issues_by_source = found.by_source
        flagged = flagged_elements(score=score, issues_by_source=issues_by_source)
        pair = compared_scores_per_singer(
            transcribed=compared_score_from_score(score, flagged=flagged), answer_key=answer_key
        )
        transcribed, answer_key = pair.transcribed, pair.answer_key
        comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)
        part_mapping = compare_part_mapping(
            transcribed=transcribed,
            answer_key=answer_key,
            systems=compared_systems_from_score(score),
        )
        survey = await self._survey_evaluator.evaluate_survey(
            pages=read_sheet.pages,
            expectation=survey_expectation_from_answer_key(sheet.answer_key_path.read_bytes()),
        )
        return ComparedSheet(
            survey=survey,
            sheet_name=sheet.name,
            comparison=comparison,
            part_mapping=part_mapping,
            flagged_issue_count=len(rule_check_issues),
            corrected_bar_count=pre_correction.corrected_voice_count,
            tokens_used=result.tokens_used + part_sheets.tokens_used,
            page_costs=result.page_costs,
            part_sheet_count=part_sheets.used_sheet_count,
            unused_part_sheet_count=part_sheets.unused_sheet_count,
        )

    async def _rule_check_issues(
        self, *, score: Score, read_sheet: _ReadSheet
    ) -> tuple[ReviewIssue, ...]:
        """Run the rule checks with the app's thresholds and page layouts, as the review does."""
        failed_page_numbers = frozenset(
            page.page_number
            for page in converted_pages(read_sheet.result.pages)
            if isinstance(page, FailedPage)
        )
        page_layouts = {
            page.page_number: page.page_layout
            for page in read_sheet.pages
            if page.page_layout is not None
        }
        rule_check_layer = RuleCheckLayer(
            settings=rule_check_settings_from_app_settings(self._settings),
            failed_page_numbers=failed_page_numbers,
            page_layouts=page_layouts,
        )
        return await rule_check_layer.run(score)

    async def _note_head_issues(
        self, *, score: Score, pages: tuple[SheetPage, ...]
    ) -> tuple[ReviewIssue, ...]:
        """Run the note head check on the page images, unless the app has it switched off."""
        note_head_settings = note_head_check_settings_from_app_settings(self._settings)
        if note_head_settings is None:
            return ()
        return await PageNoteHeadCheck(settings=note_head_settings, pages=pages).run(score)


def _missing_files_problem(sheet: EvaluationSheet) -> str | None:
    """Name the sheet's missing files, or return None when both are there."""
    missing_file_names = [
        path.name for path in (sheet.sheet_path, sheet.answer_key_path) if not path.is_file()
    ]
    if not missing_file_names:
        return None
    return f"missing {' and '.join(missing_file_names)}"


def _read_answer_key(sheet: EvaluationSheet) -> ComparedScore:
    """Read the answer key into the comparison types."""
    musicxml_bytes = sheet.answer_key_path.read_bytes()
    return compared_score_from_answer_key(musicxml_bytes)

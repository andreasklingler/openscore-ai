"""Run every check on one score version and put the issues in review order.

A check reads only its `CheckInputs`, so the same inputs give the same result and it can be
kept, see `review_check_cache.py`. Nothing here touches the database.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass

import anyio.to_thread

from app.domain.jobs.content_hash import ContentHash
from app.domain.part_sheets.reviewing.review_layer import (
    PartSheetComparisonLayer,
    filled_words_issues,
)
from app.domain.review.ai_solving.applying import resolved_issues
from app.domain.review.ai_solving.resolutions import Resolution
from app.domain.review.comparisons.twin_check import find_twin_passage_issues
from app.domain.review.corrections.automatic.automatic_corrections import (
    apply_automatic_corrections,
)
from app.domain.review.corrections.automatic.confirmed_doubts import (
    confirmed_doubts_as_settled,
    without_confirmed_doubts,
)
from app.domain.review.corrections.automatic.page_issues import (
    guessed_part_issues,
    survey_issues,
    transcription_failed_issues,
)
from app.domain.review.corrections.automatic.page_key_slip import confirmed_element_ids
from app.domain.review.model.issues.issue_id import IssueId
from app.domain.review.model.issues.issue_order import open_issues_in_review_order
from app.domain.review.model.issues.review_issue import ReviewIssue
from app.domain.review.rule_checks.layer.rule_check_layer import RuleCheckLayer
from app.domain.score.model.score import Score
from app.imaging.notes.note_head_check import NoteHeadPositionLayer
from app.imaging.notes.writer_habit_check import WriterHabitLayer
from app.imaging.pixels.page_analysis import AnalyzedPage
from app.imaging.pixels.page_pixels import UnreadablePageImageError
from app.services.checking.check_settings import ReviewCheckSettings
from app.services.checking.page_analysis_cache import PageAnalysisCache
from app.services.checking.review_check_cache import CheckInputs, CheckResult
from app.storage.engine.file_store import FileStore, StoredFileMissingError

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class _NoteHeadFindings:
    issues: tuple[ReviewIssue, ...]
    skipped_a_page: bool
    """Whether a page image could not be read."""


class ScoreChecker:
    """Checks scores; keeps the analysis of page images between checks."""

    def __init__(self, *, file_store: FileStore, check_settings: ReviewCheckSettings) -> None:
        """Read page images from `file_store` and use these thresholds."""
        self._check_settings = check_settings
        self._page_analysis_cache = PageAnalysisCache(file_store=file_store)

    async def check(self, inputs: CheckInputs) -> CheckResult:
        """Run the checks, add the page issues and sort every issue, decided ones included."""
        corrections = apply_automatic_corrections(
            score=inputs.score,
            decisions=inputs.accepted_decisions,
            resolutions=inputs.resolutions,
        )
        score = corrections.score
        rule_check_issues = await self._check_rules(score=score, inputs=inputs)
        note_heads = await self._check_note_heads(score=score, inputs=inputs)
        part_sheet_issues = await _compare_part_sheets(score=score, inputs=inputs)
        twin_issues = await _compare_twin_passages(score=score, inputs=inputs)
        music_issues = (*rule_check_issues, *note_heads.issues, *part_sheet_issues, *twin_issues)
        kept_issues = without_confirmed_doubts(issues=music_issues, score=score)
        found_issues = resolved_issues(
            issues=kept_issues, resolutions=inputs.resolutions, corrections=corrections
        )
        confirmed_issues = confirmed_doubts_as_settled(
            issues=music_issues,
            kept_issues=kept_issues,
            answered_issue_ids=corrections.handled_issue_ids,
        )
        words_issues = await anyio.to_thread.run_sync(_filled_words, score, inputs)
        listed_issues = (
            *page_issues_of(inputs),
            *corrections.issues,
            *found_issues,
            *confirmed_issues,
            *words_issues,
        )
        issues = open_issues_in_review_order(
            issues=listed_issues,
            decided_issue_ids=frozenset(),
        )
        return CheckResult(
            corrections=corrections,
            issues=issues,
            music_issues=found_issues,
            skipped_a_page=note_heads.skipped_a_page,
        )

    async def _check_rules(self, *, score: Score, inputs: CheckInputs) -> tuple[ReviewIssue, ...]:
        rule_check_layer = RuleCheckLayer(
            settings=self._check_settings.rule_checks,
            failed_page_numbers=inputs.missing_page_numbers,
            page_layouts=inputs.page_layouts,
        )
        return await rule_check_layer.run(score)

    async def _check_note_heads(self, *, score: Score, inputs: CheckInputs) -> _NoteHeadFindings:
        """Measure the note heads on the page images, unless the check is switched off.

        Heads that cannot be measured are shown only where the writer's habits make them doubtful.
        """
        note_head_check_settings = self._check_settings.note_head_check
        if note_head_check_settings is None:
            return _NoteHeadFindings(issues=(), skipped_a_page=False)
        page_image_hashes = inputs.page_image_hashes
        analyzed_pages = await anyio.to_thread.run_sync(self._analyzed_pages, page_image_hashes)
        note_head_layer = NoteHeadPositionLayer(
            settings=note_head_check_settings, pages=analyzed_pages
        )
        habit_issues = await _check_writer_habits(
            score=score, inputs=inputs, analyzed_pages=analyzed_pages
        )
        return _NoteHeadFindings(
            issues=(*await note_head_layer.run(score), *habit_issues),
            skipped_a_page=len(analyzed_pages) < len(page_image_hashes),
        )

    def _analyzed_pages(
        self, page_image_hashes: Mapping[int, ContentHash]
    ) -> dict[int, AnalyzedPage]:
        """Load and analyze each page image, from the cache where possible.

        A page whose image is missing or unreadable is left out, so the note head check skips
        its notes instead of failing the whole review state.
        """
        analyzed_pages: dict[int, AnalyzedPage] = {}
        for page_number, image_hash in page_image_hashes.items():
            try:
                analyzed_pages[page_number] = self._page_analysis_cache.analyzed_page(image_hash)
            except (StoredFileMissingError, UnreadablePageImageError) as error:
                logger.warning(
                    "Note head check skips page %d: %s", page_number, type(error).__name__
                )
        return analyzed_pages


async def _check_writer_habits(
    *, score: Score, inputs: CheckInputs, analyzed_pages: Mapping[int, AnalyzedPage]
) -> tuple[ReviewIssue, ...]:
    """A note the user put there is not doubted."""
    layer = WriterHabitLayer(habits=inputs.writer_habits, pages=analyzed_pages)
    issues = await layer.run(score)
    confirmed_ids = confirmed_element_ids(inputs.accepted_decisions)
    return tuple(issue for issue in issues if issue.target_id not in confirmed_ids)


async def _compare_part_sheets(*, score: Score, inputs: CheckInputs) -> tuple[ReviewIssue, ...]:
    """Part sheets are compared with the score; a difference the AI judged is not raised again."""
    part_sheet_layer = PartSheetComparisonLayer(
        sheets=inputs.part_sheets,
        judged_issue_ids=_judged_part_sheet_issue_ids(inputs.resolutions),
    )
    return await anyio.to_thread.run_sync(part_sheet_layer.find_issues, score)


async def _compare_twin_passages(*, score: Score, inputs: CheckInputs) -> tuple[ReviewIssue, ...]:
    """Twin passages are compared with each other; a note the user put there is not doubted."""
    issues = await anyio.to_thread.run_sync(find_twin_passage_issues, score)
    confirmed_ids = confirmed_element_ids(inputs.accepted_decisions)
    return tuple(issue for issue in issues if issue.target_id not in confirmed_ids)


def _judged_part_sheet_issue_ids(resolutions: tuple[Resolution, ...]) -> frozenset[IssueId]:
    judged_issue_ids: set[IssueId] = set()
    for resolution in resolutions:
        is_about_part_sheet = resolution.sheet_source_number is not None
        if is_about_part_sheet and resolution.issue_id is not None:
            judged_issue_ids.add(resolution.issue_id)
    return frozenset(judged_issue_ids)


def _filled_words(score: Score, inputs: CheckInputs) -> tuple[ReviewIssue, ...]:
    """Lining up a sheet takes a while, so this runs in a worker thread."""
    return filled_words_issues(score=score, sheets=inputs.part_sheets)


def page_issues_of(inputs: CheckInputs) -> tuple[ReviewIssue, ...]:
    """What is wrong with whole pages and their parts, rather than with single notes."""
    return (
        *transcription_failed_issues(inputs.missing_page_numbers),
        *guessed_part_issues(inputs.guessed_positions),
        *survey_issues(inputs.survey_notice),
    )

"""Keeps the last check of each job in memory, so a review request does not check again.

Checking a long score takes seconds, and most requests change nothing the checks read: opening
the review again, or keeping an issue. An entry is reused only while everything the checks read
is equal to what it was made from.
"""

from collections import OrderedDict
from collections.abc import Mapping
from dataclasses import dataclass

from app.domain.jobs.content_hash import ContentHash
from app.domain.jobs.job import JobId
from app.domain.learning.misreads import MisreadKind
from app.domain.part_sheets.reviewing.issue_builder import ConfirmedPartSheet
from app.domain.parts.model.part_assignment import StaffPosition, SurveyNotice
from app.domain.review.ai_solving.resolutions import Resolution
from app.domain.review.model.issues.review_issue import ReviewIssue
from app.domain.review.model.records.corrected_score import AutomaticCorrections
from app.domain.review.model.records.recorded_decisions import RecordedDecision
from app.domain.score.model.score import Score
from app.domain.sheet.layout import PageLayout

DEFAULT_CACHED_JOB_COUNT = 4
"""One user reviews one piece at a time; a few more cover switching between pieces."""


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckInputs:
    """Everything the checks of one job read."""

    score: Score
    accepted_decisions: tuple[RecordedDecision, ...]
    """The accepted fixes. A kept issue changes nothing the checks read."""
    missing_page_numbers: frozenset[int]
    page_image_hashes: Mapping[int, ContentHash]
    page_layouts: Mapping[int, PageLayout]
    guessed_positions: frozenset[StaffPosition]
    survey_notice: SurveyNotice | None
    part_sheets: tuple[ConfirmedPartSheet, ...]
    resolutions: tuple[Resolution, ...]
    writer_habits: frozenset[MisreadKind] = frozenset()
    """What the piece's writer is often misread on; empty without a writer."""


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckResult:
    """What the checks found."""

    corrections: AutomaticCorrections
    issues: tuple[ReviewIssue, ...]
    """Every issue in review order, the decided ones included."""
    music_issues: tuple[ReviewIssue, ...] = ()
    """Those of `issues` the checks of the music found; finding them is what takes long."""
    skipped_a_page: bool = False
    """Whether a page could not be checked; such a result is not worth keeping."""
    is_from_earlier_check: bool = False
    """Whether the issues are an earlier check's, shown while the new one still runs."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _Entry:
    inputs: CheckInputs
    result: CheckResult


class ReviewCheckCache:
    """The last check of each of the most recently reviewed jobs.

    Not thread-safe: use it from the event loop only. A deleted job's entry stays in memory until
    newer ones push it out.
    """

    def __init__(self, *, capacity: int = DEFAULT_CACHED_JOB_COUNT) -> None:
        """Keep the checks of at most `capacity` jobs."""
        self._capacity = capacity
        self._entries: OrderedDict[JobId, _Entry] = OrderedDict()

    def result_for(self, *, job_id: JobId, inputs: CheckInputs) -> CheckResult | None:
        """The job's kept result, if it was made from equal inputs."""
        entry = self._entries.get(job_id)
        if entry is None or entry.inputs != inputs:
            return None
        self._entries.move_to_end(job_id)
        return entry.result

    def latest_result_for(self, job_id: JobId) -> CheckResult | None:
        """The job's kept result, whatever it was made from."""
        entry = self._entries.get(job_id)
        return None if entry is None else entry.result

    def keep_result(self, *, job_id: JobId, inputs: CheckInputs, result: CheckResult) -> None:
        """Keep this result in place of the job's earlier one."""
        self._entries[job_id] = _Entry(inputs=inputs, result=result)
        self._entries.move_to_end(job_id)
        while len(self._entries) > self._capacity:
            self._entries.popitem(last=False)

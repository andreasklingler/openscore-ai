"""Answer within a second: a check that takes longer finishes behind, the earlier one is shown.

Checks run in a thread of their own, so the app keeps answering meanwhile. A finished check is
picked up by the next request, which the review screen sends on its own while one is running.
"""

import asyncio
import logging
from dataclasses import dataclass, replace
from functools import partial

from app.domain.jobs.job import JobId
from app.domain.review.corrections.automatic.automatic_corrections import (
    apply_automatic_corrections,
)
from app.domain.review.handling.earlier_issues import issues_that_still_hold
from app.domain.review.model.issues.issue_order import open_issues_in_review_order
from app.services.checking.review_check_cache import CheckInputs, CheckResult, ReviewCheckCache
from app.services.checking.score_checks import ScoreChecker, page_issues_of

SECONDS_TO_WAIT_FOR_A_CHECK = 1.0
"""Anything slower than this runs behind, so the user can keep working."""

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class _RunningCheck:
    inputs: CheckInputs
    task: asyncio.Task[CheckResult]


class BackgroundChecks:
    """The checks of the reviewed jobs. Use it from the event loop only."""

    def __init__(
        self, *, score_checker: ScoreChecker, seconds_to_wait: float = SECONDS_TO_WAIT_FOR_A_CHECK
    ) -> None:
        """Check with `score_checker` and answer after `seconds_to_wait` at the latest."""
        self._score_checker = score_checker
        self._seconds_to_wait = seconds_to_wait
        self._cache = ReviewCheckCache()
        self._running: dict[JobId, _RunningCheck] = {}

    async def result_for(self, *, job_id: JobId, inputs: CheckInputs) -> CheckResult:
        """The check of these inputs, or an earlier one of the job while it is still running.

        The first check of a job has nothing earlier to show, so it is waited for.
        """
        kept_result = self._cache.result_for(job_id=job_id, inputs=inputs)
        if kept_result is not None:
            return kept_result
        earlier_result = self._cache.latest_result_for(job_id)
        running_check = self._running_or_new_check(job_id=job_id, inputs=inputs)
        if earlier_result is not None:
            done, _ = await asyncio.wait({running_check.task}, timeout=self._seconds_to_wait)
            is_still_running = not done
            if is_still_running:
                return _shown_meanwhile(earlier_result=earlier_result, inputs=inputs)
        return await self._awaited_result(job_id=job_id, running_check=running_check)

    async def finished_result_for(self, *, job_id: JobId, inputs: CheckInputs) -> CheckResult:
        """The check of these inputs, however long it takes. A decision is only made on it."""
        kept_result = self._cache.result_for(job_id=job_id, inputs=inputs)
        if kept_result is not None:
            return kept_result
        running_check = self._running_or_new_check(job_id=job_id, inputs=inputs)
        return await self._awaited_result(job_id=job_id, running_check=running_check)

    async def _awaited_result(self, *, job_id: JobId, running_check: _RunningCheck) -> CheckResult:
        try:
            # Shielded, so a cancelled request does not cancel the check others wait for.
            return await asyncio.shield(running_check.task)
        finally:
            if running_check.task.done():
                self._forget(job_id=job_id, running_check=running_check)

    def _running_or_new_check(self, *, job_id: JobId, inputs: CheckInputs) -> _RunningCheck:
        """The job's check of these inputs, started if it is not running yet."""
        running_check = self._running.get(job_id)
        if running_check is None or running_check.inputs != inputs:
            # A thread with its own event loop, so a slow check does not stall other requests.
            check = asyncio.to_thread(asyncio.run, self._score_checker.check(inputs))
            running_check = _RunningCheck(inputs=inputs, task=asyncio.create_task(check))
            settle = partial(
                self._settle_finished_check, job_id=job_id, running_check=running_check
            )
            running_check.task.add_done_callback(settle)
            self._running[job_id] = running_check
        return running_check

    def _settle_finished_check(
        self, task: asyncio.Task[CheckResult], *, job_id: JobId, running_check: _RunningCheck
    ) -> None:
        """Keep the result of the job's latest check and log a failed one.

        A failed check, or one that could not read a page, is not kept. It stays until a request
        has taken its outcome, so a failure is answered once; the request after that checks again.
        """
        if task.cancelled():
            self._forget(job_id=job_id, running_check=running_check)
            return
        error = task.exception()
        if error is not None:
            # Only the type: the message of a failed check may quote the sheet.
            logger.error("Check of job %s failed: %s", job_id, type(error).__name__)
            return
        # A page image that could not be read may be readable next time.
        if task.result().skipped_a_page:
            return
        is_latest_check = self._running.get(job_id) is running_check
        if is_latest_check:
            self._cache.keep_result(
                job_id=job_id, inputs=running_check.inputs, result=task.result()
            )
            self._forget(job_id=job_id, running_check=running_check)

    def _forget(self, *, job_id: JobId, running_check: _RunningCheck) -> None:
        if self._running.get(job_id) is running_check:
            del self._running[job_id]


def _shown_meanwhile(*, earlier_result: CheckResult, inputs: CheckInputs) -> CheckResult:
    """The current score with what is quick to find, and the earlier findings that still hold.

    An earlier finding offers no fix here: it may depend on a bar that changed since.
    """
    corrections = apply_automatic_corrections(
        score=inputs.score,
        decisions=inputs.accepted_decisions,
        resolutions=inputs.resolutions,
    )
    still_held = issues_that_still_hold(
        issues=earlier_result.music_issues,
        checked_score=earlier_result.corrections.score,
        current_score=corrections.score,
    )
    without_fixes = tuple(
        replace(issue, suggested_action=None, other_fixes=()) for issue in still_held
    )
    issues = open_issues_in_review_order(
        issues=(*page_issues_of(inputs), *corrections.issues, *without_fixes),
        decided_issue_ids=frozenset(),
    )
    return CheckResult(corrections=corrections, issues=issues, is_from_earlier_check=True)

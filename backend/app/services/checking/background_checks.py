"""Answer within a second: a check that takes longer finishes behind, the earlier one is shown.

Checks run in a thread of their own, so the app keeps answering meanwhile. A finished check is
picked up by the next request, which the review screen sends on its own while one is running.
"""

import asyncio
from dataclasses import dataclass

from app.domain.jobs.job import JobId
from app.domain.review.corrections.automatic_corrections import apply_automatic_corrections
from app.domain.review.handling.earlier_issues import issues_that_still_hold
from app.services.checking.review_check_cache import CheckInputs, CheckResult, ReviewCheckCache
from app.services.checking.score_checks import ScoreChecker

SECONDS_TO_WAIT_FOR_A_CHECK = 1.0
"""Anything slower than this runs behind, so the user can keep working."""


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
        running_check = self._running_check(job_id=job_id, inputs=inputs)
        earlier_result = self._cache.latest_result_for(job_id)
        if earlier_result is not None:
            done, _ = await asyncio.wait({running_check.task}, timeout=self._seconds_to_wait)
            if not done:
                return _shown_meanwhile(earlier_result=earlier_result, inputs=inputs)
        result = await running_check.task
        self._finish(job_id=job_id, running_check=running_check, result=result)
        return result

    def _running_check(self, *, job_id: JobId, inputs: CheckInputs) -> _RunningCheck:
        """The job's check of these inputs, started if it is not running yet."""
        running_check = self._running.get(job_id)
        if running_check is None or running_check.inputs != inputs:
            # A thread with its own event loop, so a slow check does not stall other requests.
            check = asyncio.to_thread(asyncio.run, self._score_checker.check(inputs))
            running_check = _RunningCheck(inputs=inputs, task=asyncio.create_task(check))
            self._running[job_id] = running_check
        return running_check

    def _finish(self, *, job_id: JobId, running_check: _RunningCheck, result: CheckResult) -> None:
        if self._running.get(job_id) is running_check:
            del self._running[job_id]
        # A page image that could not be read may be readable next time, so ask again then.
        if not result.skipped_a_page:
            self._cache.keep_result(job_id=job_id, inputs=running_check.inputs, result=result)


def _shown_meanwhile(*, earlier_result: CheckResult, inputs: CheckInputs) -> CheckResult:
    """The current score, with the earlier issues that still hold."""
    corrections = apply_automatic_corrections(
        score=inputs.score,
        decisions=inputs.accepted_decisions,
        resolutions=inputs.resolutions,
    )
    issues = issues_that_still_hold(
        issues=earlier_result.issues,
        checked_score=earlier_result.corrections.score,
        current_score=corrections.score,
    )
    return CheckResult(corrections=corrections, issues=issues, is_from_earlier_check=True)

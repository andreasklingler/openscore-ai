import asyncio
import threading
from dataclasses import replace
from pathlib import Path
from typing import override
from uuid import UUID

import pytest

from app.domain.jobs.job import JobId
from app.domain.review.corrections.automatic.automatic_corrections import (
    apply_automatic_corrections,
)
from app.domain.review.rule_checks.basics.settings import RuleCheckSettings
from app.domain.score.model.score import Score
from app.services.checking.background_checks import BackgroundChecks
from app.services.checking.check_settings import ReviewCheckSettings
from app.services.checking.review_check_cache import CheckInputs, CheckResult
from app.services.checking.score_checks import ScoreChecker
from app.storage.engine.file_store import FileStore
from tests.support.sample_scores import score_with_a_tie_into_a_rest, smallest_score
from tests.unit.domain.review.handling.test_deciding import TIE_ISSUE

JOB_ID = JobId(UUID("00000000-0000-4000-8000-000000000001"))


def inputs_of(score: Score) -> CheckInputs:
    return CheckInputs(
        score=score,
        accepted_decisions=(),
        missing_page_numbers=frozenset(),
        page_image_hashes={},
        page_layouts={},
        guessed_positions=frozenset(),
        survey_notice=None,
        part_sheets=(),
        resolutions=(),
    )


class HeldBackChecker(ScoreChecker):
    """Finishes a check only once `release` is set."""

    def __init__(self, data_directory: Path) -> None:
        settings = ReviewCheckSettings(rule_checks=RuleCheckSettings(), note_head_check=None)
        super().__init__(
            file_store=FileStore(data_directory=data_directory), check_settings=settings
        )
        self.release = threading.Event()
        self.release.set()
        self.is_failing = False

    @override
    async def check(self, inputs: CheckInputs) -> CheckResult:
        self.release.wait(timeout=5)
        if self.is_failing:
            raise OSError
        corrections = apply_automatic_corrections(score=inputs.score, decisions=(), resolutions=())
        return CheckResult(corrections=corrections, issues=(TIE_ISSUE,), music_issues=(TIE_ISSUE,))


def test_a_slow_check_answers_with_the_earlier_one_until_it_is_done(tmp_path: Path) -> None:
    checker = HeldBackChecker(tmp_path)
    checks = BackgroundChecks(score_checker=checker, seconds_to_wait=0.01)
    changed_inputs = inputs_of(score_with_a_tie_into_a_rest())

    async def change_while_the_check_is_slow() -> tuple[CheckResult, CheckResult]:
        await checks.result_for(job_id=JOB_ID, inputs=inputs_of(smallest_score()))
        checker.release.clear()
        meanwhile = await checks.result_for(job_id=JOB_ID, inputs=changed_inputs)
        checker.release.set()
        finished = await checks.result_for(job_id=JOB_ID, inputs=changed_inputs)
        return meanwhile, finished

    meanwhile, finished = asyncio.run(change_while_the_check_is_slow())

    assert meanwhile.is_from_earlier_check
    assert meanwhile.corrections.score == changed_inputs.score
    assert not finished.is_from_earlier_check


def test_a_failed_check_is_run_again_by_the_next_request(tmp_path: Path) -> None:
    checker = HeldBackChecker(tmp_path)
    checks = BackgroundChecks(score_checker=checker)
    inputs = inputs_of(smallest_score())

    async def check_after_a_failure() -> CheckResult:
        checker.is_failing = True
        with pytest.raises(OSError):
            await checks.result_for(job_id=JOB_ID, inputs=inputs)
        checker.is_failing = False
        return await checks.result_for(job_id=JOB_ID, inputs=inputs)

    result = asyncio.run(check_after_a_failure())

    assert not result.is_from_earlier_check


def test_an_earlier_finding_shown_meanwhile_offers_no_fix(tmp_path: Path) -> None:
    checker = HeldBackChecker(tmp_path)
    checks = BackgroundChecks(score_checker=checker, seconds_to_wait=0.01)
    score = score_with_a_tie_into_a_rest()
    retitled_inputs = inputs_of(replace(score, title="Ave"))

    async def retitle_while_the_check_is_slow() -> CheckResult:
        await checks.result_for(job_id=JOB_ID, inputs=inputs_of(score))
        checker.release.clear()
        meanwhile = await checks.result_for(job_id=JOB_ID, inputs=retitled_inputs)
        checker.release.set()
        return meanwhile

    (issue,) = asyncio.run(retitle_while_the_check_is_slow()).issues

    assert (issue.issue_id, issue.suggested_action) == (TIE_ISSUE.issue_id, None)


def test_a_decision_waits_for_the_finished_check(tmp_path: Path) -> None:
    checker = HeldBackChecker(tmp_path)
    checks = BackgroundChecks(score_checker=checker, seconds_to_wait=0.01)
    changed_inputs = inputs_of(score_with_a_tie_into_a_rest())

    async def decide_while_the_check_is_slow() -> CheckResult:
        await checks.result_for(job_id=JOB_ID, inputs=inputs_of(smallest_score()))
        checker.release.clear()
        asyncio.get_running_loop().call_later(0.05, checker.release.set)
        return await checks.finished_result_for(job_id=JOB_ID, inputs=changed_inputs)

    result = asyncio.run(decide_while_the_check_is_slow())

    assert not result.is_from_earlier_check


def test_a_slow_check_that_failed_is_reported_to_the_next_request(tmp_path: Path) -> None:
    checker = HeldBackChecker(tmp_path)
    checks = BackgroundChecks(score_checker=checker, seconds_to_wait=0.01)
    changed_inputs = inputs_of(score_with_a_tie_into_a_rest())

    async def ask_again_after_the_slow_check_failed() -> None:
        await checks.result_for(job_id=JOB_ID, inputs=inputs_of(smallest_score()))
        checker.release.clear()
        checker.is_failing = True
        await checks.result_for(job_id=JOB_ID, inputs=changed_inputs)
        checker.release.set()
        # The check now finishes with no request waiting for it.
        await asyncio.sleep(0.2)
        checker.is_failing = False
        await checks.result_for(job_id=JOB_ID, inputs=changed_inputs)

    with pytest.raises(OSError):
        asyncio.run(ask_again_after_the_slow_check_failed())

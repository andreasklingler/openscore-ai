import asyncio
import threading
from pathlib import Path
from typing import override
from uuid import UUID

from app.domain.jobs.job import JobId
from app.domain.review.corrections.automatic_corrections import apply_automatic_corrections
from app.domain.review.rule_checks.basics.settings import RuleCheckSettings
from app.domain.score.model.score import Score
from app.services.checking.background_checks import BackgroundChecks
from app.services.checking.check_settings import ReviewCheckSettings
from app.services.checking.review_check_cache import CheckInputs, CheckResult
from app.services.checking.score_checks import ScoreChecker
from app.storage.engine.file_store import FileStore
from tests.support.sample_scores import score_with_a_tie_into_a_rest, smallest_score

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

    @override
    async def check(self, inputs: CheckInputs) -> CheckResult:
        self.release.wait()
        corrections = apply_automatic_corrections(score=inputs.score, decisions=(), resolutions=())
        return CheckResult(corrections=corrections, issues=())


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

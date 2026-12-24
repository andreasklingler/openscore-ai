from dataclasses import replace
from uuid import UUID

from app.domain.jobs.job import (
    JobId,
)
from app.domain.review.model.corrected_score import (
    AutomaticCorrections,
)
from app.services.review.review_check_cache import (
    CheckInputs,
    CheckResult,
    ReviewCheckCache,
)
from tests.support.sample_scores import score_with_a_tie_into_a_rest, smallest_score

FIRST_JOB = JobId(UUID("00000000-0000-4000-8000-000000000001"))
SECOND_JOB = JobId(UUID("00000000-0000-4000-8000-000000000002"))


def inputs_of_smallest_score() -> CheckInputs:
    return CheckInputs(
        score=smallest_score(),
        accepted_decisions=(),
        missing_page_numbers=frozenset(),
        page_image_hashes={},
        page_layouts={},
        guessed_positions=frozenset(),
        survey_notice=None,
        part_sheets=(),
        resolutions=(),
    )


def empty_result() -> CheckResult:
    return CheckResult(
        corrections=AutomaticCorrections(score=smallest_score(), issues=()), issues=()
    )


def test_a_result_is_reused_for_equal_inputs() -> None:
    cache = ReviewCheckCache()
    result = empty_result()
    cache.keep_result(job_id=FIRST_JOB, inputs=inputs_of_smallest_score(), result=result)

    assert cache.result_for(job_id=FIRST_JOB, inputs=inputs_of_smallest_score()) is result


def test_a_changed_score_is_checked_again() -> None:
    cache = ReviewCheckCache()
    cache.keep_result(job_id=FIRST_JOB, inputs=inputs_of_smallest_score(), result=empty_result())
    changed_inputs = replace(inputs_of_smallest_score(), score=score_with_a_tie_into_a_rest())

    assert cache.result_for(job_id=FIRST_JOB, inputs=changed_inputs) is None


def test_the_job_used_longest_ago_is_dropped_when_the_cache_is_full() -> None:
    cache = ReviewCheckCache(capacity=1)
    cache.keep_result(job_id=FIRST_JOB, inputs=inputs_of_smallest_score(), result=empty_result())
    cache.keep_result(job_id=SECOND_JOB, inputs=inputs_of_smallest_score(), result=empty_result())

    assert cache.result_for(job_id=FIRST_JOB, inputs=inputs_of_smallest_score()) is None

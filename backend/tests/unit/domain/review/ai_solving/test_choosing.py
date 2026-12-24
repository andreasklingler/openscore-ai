from app.domain.review.ai_solving.choosing import resolutions_from_verdicts
from app.domain.review.ai_solving.resolutions import Certainty, Resolution
from tests.unit.domain.review.ai_solving.builders import (
    SOPRANO_NOTE,
    change_to_d,
    verdict,
)


def _left_to_user(resolutions: tuple[Resolution, ...]) -> list[str]:
    return [resolution.element_id for resolution in resolutions if resolution.is_left_to_user]


def test_the_least_certain_verdicts_stay_cases_up_to_the_limit() -> None:
    verdicts = (
        verdict("P1-pg1-m1-v1-e1", certainty=Certainty.LIKELY),
        verdict("P1-pg1-m1-v1-e2", certainty=Certainty.SURE),
        verdict("P1-pg1-m1-v1-e3", certainty=Certainty.UNSURE),
        verdict("P1-pg1-m1-v1-e4", certainty=Certainty.UNSURE, edits=(change_to_d(),)),
    )

    resolutions = resolutions_from_verdicts(verdicts=verdicts, max_cases=2, other_case_count=0)

    assert _left_to_user(resolutions) == ["P1-pg1-m1-v1-e3", "P1-pg1-m1-v1-e4"]
    assert len(resolutions) == len(verdicts)


def test_cases_the_ai_did_not_judge_count_towards_the_limit() -> None:
    verdicts = (verdict(SOPRANO_NOTE, certainty=Certainty.UNSURE),)

    resolutions = resolutions_from_verdicts(verdicts=verdicts, max_cases=5, other_case_count=7)

    assert _left_to_user(resolutions) == []


def test_a_sure_verdict_is_never_a_case() -> None:
    verdicts = (verdict(SOPRANO_NOTE, certainty=Certainty.SURE),)

    resolutions = resolutions_from_verdicts(verdicts=verdicts, max_cases=5, other_case_count=0)

    assert _left_to_user(resolutions) == []

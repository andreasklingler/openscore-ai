from app.domain.review.ai_solving.choosing import resolutions_from_verdicts
from app.domain.review.ai_solving.resolutions import Certainty, Resolution
from tests.unit.domain.review.ai_solving.builders import (
    SOPRANO_NOTE,
    change_to_d,
    verdict,
)


def _left_to_user(resolutions: tuple[Resolution, ...]) -> list[str]:
    return [resolution.element_id for resolution in resolutions if resolution.is_left_to_user]


def test_every_verdict_the_ai_is_not_sure_of_stays_a_case() -> None:
    verdicts = (
        verdict("P1-pg1-m1-v1-e1", certainty=Certainty.LIKELY),
        verdict("P1-pg1-m1-v1-e2", certainty=Certainty.SURE),
        verdict("P1-pg1-m1-v1-e3", certainty=Certainty.UNSURE),
        verdict("P1-pg1-m1-v1-e4", certainty=Certainty.UNSURE, edits=(change_to_d(),)),
    )

    resolutions = resolutions_from_verdicts(verdicts=verdicts)

    assert _left_to_user(resolutions) == [
        "P1-pg1-m1-v1-e1",
        "P1-pg1-m1-v1-e3",
        "P1-pg1-m1-v1-e4",
    ]
    assert len(resolutions) == len(verdicts)


def test_a_sure_verdict_is_never_a_case() -> None:
    verdicts = (verdict(SOPRANO_NOTE, certainty=Certainty.SURE),)

    resolutions = resolutions_from_verdicts(verdicts=verdicts)

    assert _left_to_user(resolutions) == []

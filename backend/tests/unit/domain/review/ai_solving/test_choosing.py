from app.domain.review.ai_solving.choosing import (
    resolutions_from_verdicts,
)
from app.domain.review.ai_solving.resolutions import (
    Certainty,
    Resolution,
)
from tests.unit.domain.review.ai_solving.builders import (
    ALTO_NOTE,
    SOPRANO_NOTE,
    change_to_d,
    change_to_e,
    harmony_verdict,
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


def test_a_change_goes_to_the_user_before_an_equally_uncertain_keep() -> None:
    verdicts = (
        verdict(SOPRANO_NOTE, certainty=Certainty.UNSURE),
        verdict(ALTO_NOTE, certainty=Certainty.UNSURE, edits=(change_to_d(ALTO_NOTE),)),
    )

    resolutions = resolutions_from_verdicts(verdicts=verdicts, max_cases=1, other_case_count=0)

    assert _left_to_user(resolutions) == [ALTO_NOTE]


def test_cases_the_ai_did_not_judge_count_towards_the_limit() -> None:
    verdicts = (verdict(SOPRANO_NOTE, certainty=Certainty.UNSURE),)

    resolutions = resolutions_from_verdicts(verdicts=verdicts, max_cases=5, other_case_count=7)

    assert _left_to_user(resolutions) == []


def test_a_sure_verdict_is_never_a_case() -> None:
    verdicts = (verdict(SOPRANO_NOTE, certainty=Certainty.SURE),)

    resolutions = resolutions_from_verdicts(verdicts=verdicts, max_cases=5, other_case_count=0)

    assert _left_to_user(resolutions) == []


def test_a_harmony_doubt_is_only_stored_as_a_change_the_ai_is_not_unsure_of() -> None:
    edits = (change_to_d(),)
    verdicts = (
        harmony_verdict(SOPRANO_NOTE, certainty=Certainty.UNSURE, edits=edits),
        harmony_verdict(SOPRANO_NOTE, certainty=Certainty.SURE),
        harmony_verdict(ALTO_NOTE, certainty=Certainty.LIKELY, edits=edits),
    )

    resolutions = resolutions_from_verdicts(verdicts=verdicts, max_cases=5, other_case_count=0)

    assert [resolution.element_id for resolution in resolutions] == [ALTO_NOTE]
    assert _left_to_user(resolutions) == []


def test_a_suggestion_that_would_take_back_an_applied_change_is_not_stored() -> None:
    verdicts = (
        verdict(SOPRANO_NOTE, certainty=Certainty.SURE, edits=(change_to_d(),)),
        verdict(SOPRANO_NOTE, certainty=Certainty.UNSURE, edits=(change_to_e(),)),
    )

    resolutions = resolutions_from_verdicts(verdicts=verdicts, max_cases=5, other_case_count=0)

    assert [resolution.edits for resolution in resolutions] == [(change_to_d(),)]


def test_only_one_open_case_of_a_note_suggests_a_change() -> None:
    verdicts = (
        verdict(SOPRANO_NOTE, certainty=Certainty.UNSURE, edits=(change_to_d(),)),
        verdict(SOPRANO_NOTE, certainty=Certainty.UNSURE, edits=(change_to_e(),)),
    )

    resolutions = resolutions_from_verdicts(verdicts=verdicts, max_cases=5, other_case_count=0)

    assert [resolution.edits for resolution in resolutions] == [(change_to_d(),)]

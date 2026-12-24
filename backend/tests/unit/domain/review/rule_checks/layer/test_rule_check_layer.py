import asyncio
from dataclasses import replace

from app.domain.review.model.issues import (
    ReviewIssue,
)
from app.domain.review.model.review_layer import (
    ReviewLayer,
)
from app.domain.review.rule_checks.basics.settings import (
    RuleCheckSettings,
)
from app.domain.review.rule_checks.layer.rule_check_layer import (
    ALL_RULE_CHECKS,
    RuleCheckLayer,
)
from app.domain.score.model.score import (
    Score,
)
from tests.unit.domain.review.rule_checks.score_builders import (
    full_measure,
    measure_with_events,
    quarter_note,
    score_of,
)


def _run_layer(*, layer: ReviewLayer, score: Score) -> tuple[ReviewIssue, ...]:
    return asyncio.run(layer.run(score))


def _score_with_two_findings() -> Score:
    """No time signature in the first measure, and a tie that leads nowhere at the end."""
    first_measure = replace(full_measure(0), printed_time_signature=None)
    tied_last_note = replace(quarter_note("P1-pg1-m2-v1-e1"), tied_to_next=True)
    last_measure = measure_with_events(index=1, events=(tied_last_note,))
    return score_of(first_measure, last_measure)


def test_layer_is_named_rule_checks() -> None:
    # Typed as the protocol, so pyright checks that the layer implements it.
    layer: ReviewLayer = RuleCheckLayer(
        settings=RuleCheckSettings(), failed_page_numbers=frozenset()
    )

    assert layer.name == "rule_checks"


def test_layer_runs_all_fourteen_checks() -> None:
    assert len(ALL_RULE_CHECKS) == 14


def test_clean_score_has_no_issues() -> None:
    layer = RuleCheckLayer(settings=RuleCheckSettings(), failed_page_numbers=frozenset())
    score = score_of(full_measure(0), full_measure(1))

    issues = _run_layer(layer=layer, score=score)

    assert issues == ()


def test_layer_collects_the_issues_of_every_check() -> None:
    layer = RuleCheckLayer(settings=RuleCheckSettings(), failed_page_numbers=frozenset())

    issues = _run_layer(layer=layer, score=_score_with_two_findings())

    assert [issue.issue_id for issue in issues] == [
        "tie_target:P1-pg1-m2-v1-e1:tie",
        "missing_start_signatures:P1-pg1-m1:time",
    ]


def test_layer_passes_the_failed_pages_to_the_checks() -> None:
    layer = RuleCheckLayer(settings=RuleCheckSettings(), failed_page_numbers=frozenset({2}))
    score = _score_with_two_findings()

    issues = _run_layer(layer=layer, score=score)

    assert [issue.check_name for issue in issues] == ["missing_start_signatures"]


def test_layer_passes_the_settings_to_the_checks() -> None:
    unsure_threshold = RuleCheckSettings(low_confidence_threshold=0.95)
    layer = RuleCheckLayer(settings=unsure_threshold, failed_page_numbers=frozenset())
    score = score_of(full_measure(0))

    issues = _run_layer(layer=layer, score=score)

    assert {issue.check_name for issue in issues} == {"low_confidence"}

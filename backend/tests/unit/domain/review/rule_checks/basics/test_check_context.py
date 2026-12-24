from app.domain.review.rule_checks.basics.check_context import (
    build_check_context,
)
from app.domain.review.rule_checks.basics.settings import (
    RuleCheckSettings,
)
from app.domain.score.basics.signatures import (
    Clef,
)
from tests.unit.domain.review.rule_checks.score_builders import (
    FOUR_FOUR,
    context_with_failed_pages,
    full_measure,
    score_of,
)


def test_context_holds_the_views_of_every_part() -> None:
    score = score_of(full_measure(0), full_measure(1))
    settings = RuleCheckSettings(max_ledger_lines=3)

    context = build_check_context(
        score=score, settings=settings, failed_page_numbers=frozenset({2})
    )

    only_part_views = context.part_views[0]
    assert context.settings == settings
    assert context.failed_page_numbers == frozenset({2})
    assert only_part_views.part == score.parts[0]
    assert only_part_views.signatures_per_measure[1].time_signature == FOUR_FOUR
    assert only_part_views.signatures_per_measure[1].clef_on_staff(1) == Clef.TREBLE
    assert len(only_part_views.voice_lines[0].measures) == 2


def test_failed_page_between_two_pages_is_found() -> None:
    context = context_with_failed_pages(
        score=score_of(full_measure(0)), failed_page_numbers=frozenset({2})
    )

    assert context.has_failed_page_between(earlier_page_number=1, later_page_number=3)


def test_failed_page_on_either_end_is_not_between() -> None:
    context = context_with_failed_pages(
        score=score_of(full_measure(0)), failed_page_numbers=frozenset({1, 3})
    )

    assert not context.has_failed_page_between(earlier_page_number=1, later_page_number=3)


def test_any_failed_page_after_the_earlier_page_counts_when_nothing_follows() -> None:
    context = context_with_failed_pages(
        score=score_of(full_measure(0)), failed_page_numbers=frozenset({5})
    )

    assert context.has_failed_page_between(earlier_page_number=3, later_page_number=None)


def test_no_failed_page_between_without_failed_pages() -> None:
    context = context_with_failed_pages(
        score=score_of(full_measure(0)), failed_page_numbers=frozenset()
    )

    assert not context.has_failed_page_between(earlier_page_number=1, later_page_number=None)

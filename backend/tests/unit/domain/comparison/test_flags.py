import pytest

from app.domain.comparison.flags import (
    FlagCounts,
    FlagScore,
    sum_flag_scores,
)


def test_flag_rates_relate_flags_to_wrong_events() -> None:
    counts = FlagCounts(
        read_event_count=20,
        wrong_event_count=4,
        flagged_event_count=5,
        flagged_wrong_event_count=1,
    )

    assert counts.flagged_wrong_rate() == 0.25
    assert counts.false_flag_count() == 4
    assert counts.false_flag_rate() == pytest.approx(0.8)


def test_flag_rates_without_wrong_or_flagged_events_are_not_available() -> None:
    counts = FlagCounts(read_event_count=3)

    assert counts.flagged_wrong_rate() is None
    assert counts.false_flag_rate() is None


def test_flag_scores_are_pooled_per_check() -> None:
    first = FlagScore(
        all_checks=FlagCounts(read_event_count=2, flagged_event_count=1),
        note_head_check=FlagCounts(read_event_count=2),
    )
    second = FlagScore(
        all_checks=FlagCounts(read_event_count=3, wrong_event_count=1),
        note_head_check=FlagCounts(read_event_count=3, flagged_event_count=2),
    )

    total = sum_flag_scores((first, second))

    assert total.all_checks == FlagCounts(
        read_event_count=5, wrong_event_count=1, flagged_event_count=1
    )
    assert total.note_head_check == FlagCounts(read_event_count=5, flagged_event_count=2)

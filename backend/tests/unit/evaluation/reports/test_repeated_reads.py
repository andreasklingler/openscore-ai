from app.evaluation.reports.evaluation_report import (
    evaluation_totals,
)
from app.evaluation.reports.repeated_reads import (
    reads_summary_text,
)


def test_the_summary_gives_mean_and_range_of_each_rate() -> None:
    totals = evaluation_totals(compared_sheets=[], failed_sheets=[], price=None)
    better = totals.model_copy(update={"pitch_accuracy": 0.9})
    worse = totals.model_copy(update={"pitch_accuracy": 0.7})

    summary = reads_summary_text((better, worse))

    assert "  pitch: 0.800 (0.700 to 0.900)" in summary
    assert "  event errors: n/a" in summary

from app.core.config import (
    ModelPrice,
)
from app.domain.comparison.survey_comparison import (
    SurveyCounts,
)
from app.evaluation.reports.survey_report import (
    survey_lines,
    survey_totals,
)
from app.evaluation.runs.survey_evaluation import (
    SurveyedSheet,
)


def test_surveys_are_pooled_with_their_cost_and_time() -> None:
    counts = SurveyCounts(
        is_title_right=True,
        is_composer_right=False,
        performer_count=4,
        found_performer_count=3,
        extra_performer_count=1,
    )
    sheet = SurveyedSheet(
        counts=counts, input_tokens=1000, output_tokens=100, call_duration_seconds=4.0
    )
    price = ModelPrice(input_usd_per_million_tokens=1.0, output_usd_per_million_tokens=10.0)

    totals = survey_totals(sheets=(sheet, None, sheet), price=price)

    assert (totals.right_title_count, totals.title_count) == (2, 2)
    assert (totals.right_composer_count, totals.composer_count) == (0, 2)
    assert totals.extra_performer_count == 2
    assert totals.cost_usd == price.cost_usd(input_tokens=2000, output_tokens=200)
    assert "4.0 seconds per survey" in survey_lines(totals)[0]

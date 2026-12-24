"""The survey's part of the evaluation report: per sheet, in total and as a line of text."""

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from app.core.config import (
    ModelPrice,
)
from app.evaluation.runs.survey_evaluation import (
    SurveyedSheet,
)


class SurveyReport(BaseModel):
    """One sheet's survey; see `SurveyCounts` for the fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    is_title_right: bool | None
    is_composer_right: bool | None
    performer_count: int
    found_performer_count: int
    extra_performer_count: int
    input_tokens: int
    output_tokens: int
    call_duration_seconds: float | None


class SurveyTotals(BaseModel):
    """The surveys of all sheets, pooled.

    Attributes:
        surveyed_sheet_count: Sheets whose survey answered.
        title_count: Of those, sheets whose answer key has a title.
        composer_count: Of those, sheets whose answer key has a composer.
        cost_usd: Cost of all survey calls; None without a price for the survey model.
        seconds_per_survey: Mean call time over the surveys that have one.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    surveyed_sheet_count: int = 0
    title_count: int = 0
    right_title_count: int = 0
    composer_count: int = 0
    right_composer_count: int = 0
    performer_count: int = 0
    found_performer_count: int = 0
    extra_performer_count: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None
    seconds_per_survey: float | None = None


def survey_report(sheet: SurveyedSheet | None) -> SurveyReport | None:
    """Describe one sheet's survey for the report; None without one."""
    if sheet is None:
        return None
    counts = sheet.counts
    return SurveyReport(
        is_title_right=counts.is_title_right,
        is_composer_right=counts.is_composer_right,
        performer_count=counts.performer_count,
        found_performer_count=counts.found_performer_count,
        extra_performer_count=counts.extra_performer_count,
        input_tokens=sheet.input_tokens,
        output_tokens=sheet.output_tokens,
        call_duration_seconds=sheet.call_duration_seconds,
    )


def survey_totals(
    *, sheets: Sequence[SurveyedSheet | None], price: ModelPrice | None
) -> SurveyTotals:
    """Pool the surveys that answered; `price` is the survey model's."""
    surveyed = [sheet for sheet in sheets if sheet is not None]
    counts = [sheet.counts for sheet in surveyed]
    input_tokens = sum(sheet.input_tokens for sheet in surveyed)
    output_tokens = sum(sheet.output_tokens for sheet in surveyed)
    cost_usd = None
    if price is not None:
        cost_usd = price.cost_usd(input_tokens=input_tokens, output_tokens=output_tokens)
    durations = [
        sheet.call_duration_seconds for sheet in surveyed if sheet.call_duration_seconds is not None
    ]
    return SurveyTotals(
        seconds_per_survey=sum(durations) / len(durations) if durations else None,
        surveyed_sheet_count=len(surveyed),
        title_count=sum(1 for count in counts if count.is_title_right is not None),
        right_title_count=sum(1 for count in counts if count.is_title_right),
        composer_count=sum(1 for count in counts if count.is_composer_right is not None),
        right_composer_count=sum(1 for count in counts if count.is_composer_right),
        performer_count=sum(count.performer_count for count in counts),
        found_performer_count=sum(count.found_performer_count for count in counts),
        extra_performer_count=sum(count.extra_performer_count for count in counts),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_usd=cost_usd,
    )


def survey_lines(totals: SurveyTotals) -> list[str]:
    """One line for the table, only when some sheet was surveyed."""
    if totals.surveyed_sheet_count == 0:
        return []
    cost_text = "n/a" if totals.cost_usd is None else f"{totals.cost_usd:.4f}"
    seconds_text = (
        "n/a" if totals.seconds_per_survey is None else f"{totals.seconds_per_survey:.1f}"
    )
    return [
        f"Survey of {totals.surveyed_sheet_count} sheets: "
        f"title right on {totals.right_title_count} of {totals.title_count}, "
        f"composer on {totals.right_composer_count} of {totals.composer_count}, "
        f"{totals.found_performer_count} of {totals.performer_count} performers found, "
        f"{totals.extra_performer_count} extra; "
        f"{totals.input_tokens + totals.output_tokens} tokens, cost USD {cost_text}, "
        f"{seconds_text} seconds per survey"
    ]

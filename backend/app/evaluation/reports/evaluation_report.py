"""The evaluation report: numbers per sheet and in total, as a JSON file and a printed table.

The report holds numbers only, plus the reader's provider, model, reasoning effort,
temperature, prompt version, schema version and model price, so two runs can be compared
(docs/spec/modules/evaluation.md#report). Rates are `None`
("n/a" in the table) when there is nothing to divide by.

Totals pool the raw counts: a failed sheet adds its answer-key events to both the total edit
distance and the total events, and is left out of every other measure. Each compared sheet
also gets its numbers per part, and the totals per part number pool the compared sheets only.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import assert_never

from app.core.config import ModelPrice
from app.domain.comparison.event_counts import EventCounts, PartComparison, sum_event_counts
from app.domain.comparison.flags import FlagCounts, FlagScore, sum_flag_counts, sum_flag_scores
from app.domain.comparison.mark_comparison import MarkCounts, sum_mark_counts
from app.domain.comparison.part_mapping_comparison import ComparedSystem, PartMappingComparison
from app.evaluation.reports.report_models import (
    ComparedSheetReport,
    EvaluationReport,
    EvaluationRunInfo,
    EvaluationTotals,
    FailedSheetReport,
    FlagCountsReport,
    FlagScoreReport,
    MarkReport,
    PartMappingReport,
    PartReport,
    PartTotals,
    SystemReport,
)
from app.evaluation.reports.survey_report import survey_report, survey_totals
from app.evaluation.runs.reading_cost import reading_cost_summary
from app.evaluation.runs.sheet_evaluation import (
    ComparedSheet,
    FailedSheet,
    SheetOutcome,
    SkippedSheet,
)

CHARACTERS_REPLACED_IN_FILE_NAMES = ("/", ":", " ")
FILE_NAME_REPLACEMENT = "-"
REPORT_FILE_SUFFIX = ".json"


def evaluation_report_from_outcomes(
    *,
    run: EvaluationRunInfo,
    outcomes: Sequence[SheetOutcome],
    survey_price: ModelPrice | None = None,
) -> EvaluationReport:
    """Turn the outcome of every sheet into the report, with the totals."""
    compared_sheets: list[ComparedSheet] = []
    failed_sheets: list[FailedSheet] = []
    skipped_sheets: list[SkippedSheet] = []
    for outcome in outcomes:
        match outcome:
            case ComparedSheet():
                compared_sheets.append(outcome)
            case FailedSheet():
                failed_sheets.append(outcome)
            case SkippedSheet():
                skipped_sheets.append(outcome)
            case _:
                assert_never(outcome)
    price = run.model_price
    return EvaluationReport(
        run=run,
        compared_sheets=tuple(
            _compared_sheet_report(sheet=sheet, price=price) for sheet in compared_sheets
        ),
        failed_sheets=tuple(
            _failed_sheet_report(sheet=sheet, price=price) for sheet in failed_sheets
        ),
        skipped_sheet_names=tuple(sheet.sheet_name for sheet in skipped_sheets),
        totals=evaluation_totals(
            compared_sheets=compared_sheets, failed_sheets=failed_sheets, price=price
        ).model_copy(
            update={
                "survey": survey_totals(
                    sheets=[sheet.survey for sheet in compared_sheets], price=survey_price
                )
            }
        ),
    )


def evaluation_totals(
    *,
    compared_sheets: Sequence[ComparedSheet],
    failed_sheets: Sequence[FailedSheet],
    price: ModelPrice | None,
) -> EvaluationTotals:
    """Pool the raw counts of every compared and failed sheet.

    Args:
        compared_sheets: The sheets that were read and compared.
        failed_sheets: The sheets the app could not read.
        price: The model's price, for the cost per page; None leaves the cost out.
    """
    compared_counts = sum_event_counts(sheet.comparison.event_counts() for sheet in compared_sheets)
    failed_event_count = sum(sheet.answer_key_event_count for sheet in failed_sheets)
    total_edit_distance = compared_counts.edit_distance + failed_event_count
    total_answer_key_events = compared_counts.answer_key_event_count + failed_event_count
    total_measure_count_difference = sum(
        abs(sheet.comparison.measure_count_difference) for sheet in compared_sheets
    )
    total_flagged_issues = sum(sheet.flagged_issue_count for sheet in compared_sheets)
    read_sheets = [*compared_sheets, *failed_sheets]
    total_tokens_used = sum(sheet.tokens_used for sheet in read_sheets)
    page_costs = [page_cost for sheet in read_sheets for page_cost in sheet.page_costs]
    part_mappings = [sheet.part_mapping for sheet in compared_sheets]
    return EvaluationTotals(
        event_error_rate=_rate_or_none(part=total_edit_distance, whole=total_answer_key_events),
        pitch_accuracy=compared_counts.pitch_accuracy(),
        length_accuracy=compared_counts.length_accuracy(),
        measure_count_difference=total_measure_count_difference,
        flagged_issue_count=total_flagged_issues,
        corrected_bar_count=sum(sheet.corrected_bar_count for sheet in compared_sheets),
        tokens_used=total_tokens_used,
        reading=reading_cost_summary(page_costs=page_costs, price=price),
        system_count=sum(part_mapping.system_count for part_mapping in part_mappings),
        correctly_mapped_system_count=sum(
            part_mapping.correctly_mapped_system_count() for part_mapping in part_mappings
        ),
        flag_score=_flag_score_report(
            sum_flag_scores(sheet.comparison.flag_score() for sheet in compared_sheets),
            part_sheets=_part_sheet_use(compared_sheets),
        ),
        parts=_part_totals(compared_sheets),
        marks=_mark_reports(
            sum_mark_counts(
                mark_counts
                for sheet in compared_sheets
                for mark_counts in sheet.comparison.mark_counts()
            )
        ),
    )


def _part_totals(compared_sheets: Sequence[ComparedSheet]) -> tuple[PartTotals, ...]:
    """Pool the counts of each part number over the compared sheets, in part number order."""
    event_counts_by_part_number: defaultdict[int, list[EventCounts]] = defaultdict(list)
    for sheet in compared_sheets:
        for part_comparison in sheet.comparison.part_comparisons:
            event_counts_by_part_number[part_comparison.part_number].append(
                part_comparison.event_counts
            )
    part_totals: list[PartTotals] = []
    for part_number in sorted(event_counts_by_part_number):
        pooled_counts = sum_event_counts(event_counts_by_part_number[part_number])
        part_totals.append(
            PartTotals(
                part_number=part_number,
                event_error_rate=pooled_counts.event_error_rate(),
                pitch_accuracy=pooled_counts.pitch_accuracy(),
                length_accuracy=pooled_counts.length_accuracy(),
            )
        )
    return tuple(part_totals)


def report_file_name(run: EvaluationRunInfo) -> str:
    """Name the report `<date>T<time>-<model>[-<effort>]-<prompt version>.json`, file-name safe.

    Seconds are kept, so runs started in the same minute get different files. The reasoning
    effort is named only when one was sent, so runs that differ only in effort are told apart.
    Further reads of a repeated run add `-read<number>`.
    """
    start_time_text = run.started_at.strftime("%Y-%m-%dT%H:%M:%S")
    setup_parts = [run.model]
    if run.reasoning_effort is not None:
        setup_parts.append(run.reasoning_effort.value)
    setup_text = "-".join(setup_parts)
    name = f"{start_time_text}-{setup_text}-{run.prompt_version}"
    if run.read_number > 1:
        name = f"{name}-read{run.read_number}"
    for character in CHARACTERS_REPLACED_IN_FILE_NAMES:
        name = name.replace(character, FILE_NAME_REPLACEMENT)
    return name + REPORT_FILE_SUFFIX


def _compared_sheet_report(
    *, sheet: ComparedSheet, price: ModelPrice | None
) -> ComparedSheetReport:
    comparison = sheet.comparison
    event_counts = comparison.event_counts()
    return ComparedSheetReport(
        sheet_name=sheet.sheet_name,
        event_error_rate=event_counts.event_error_rate(),
        pitch_accuracy=event_counts.pitch_accuracy(),
        length_accuracy=event_counts.length_accuracy(),
        measure_count_difference=comparison.measure_count_difference,
        flagged_issue_count=sheet.flagged_issue_count,
        corrected_bar_count=sheet.corrected_bar_count,
        tokens_used=sheet.tokens_used,
        reading=reading_cost_summary(page_costs=sheet.page_costs, price=price),
        parts=tuple(
            _part_report(part_comparison) for part_comparison in comparison.part_comparisons
        ),
        part_mapping=_part_mapping_report(sheet.part_mapping),
        marks=_mark_reports(comparison.mark_counts()),
        flag_score=_flag_score_report(
            comparison.flag_score(), part_sheets=_part_sheet_use((sheet,))
        ),
        survey=survey_report(sheet.survey),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _PartSheetUse:
    """The part sheets of the sheets reported on, and what they alone flag."""

    used_count: int
    unused_count: int
    flag_counts: FlagCounts | None


def _part_sheet_use(compared_sheets: Sequence[ComparedSheet]) -> _PartSheetUse:
    """Flags are pooled over the sheets that had a part sheet compared; None if none had."""
    with_part_sheets = [sheet for sheet in compared_sheets if sheet.part_sheet_count]
    flag_counts = None
    if with_part_sheets:
        flag_counts = sum_flag_counts(
            sheet.comparison.flag_score().part_sheet_check for sheet in with_part_sheets
        )
    return _PartSheetUse(
        used_count=sum(sheet.part_sheet_count for sheet in compared_sheets),
        unused_count=sum(sheet.unused_part_sheet_count for sheet in compared_sheets),
        flag_counts=flag_counts,
    )


def _flag_score_report(flag_score: FlagScore, *, part_sheets: _PartSheetUse) -> FlagScoreReport:
    part_sheet_check = None
    if part_sheets.flag_counts is not None:
        part_sheet_check = _flag_counts_report(part_sheets.flag_counts)
    return FlagScoreReport(
        all_checks=_flag_counts_report(flag_score.all_checks),
        note_head_check=_flag_counts_report(flag_score.note_head_check),
        part_sheet_check=part_sheet_check,
        part_sheet_count=part_sheets.used_count,
        unused_part_sheet_count=part_sheets.unused_count,
    )


def _flag_counts_report(counts: FlagCounts) -> FlagCountsReport:
    return FlagCountsReport(
        read_event_count=counts.read_event_count,
        wrong_event_count=counts.wrong_event_count,
        flagged_event_count=counts.flagged_event_count,
        flagged_wrong_event_count=counts.flagged_wrong_event_count,
        flagged_wrong_rate=counts.flagged_wrong_rate(),
        false_flag_rate=counts.false_flag_rate(),
    )


def _mark_reports(mark_counts: Sequence[MarkCounts]) -> tuple[MarkReport, ...]:
    return tuple(
        MarkReport(
            category=counts.category,
            found_count=counts.matched_count,
            answer_key_count=counts.answer_key_count,
            extra_count=counts.transcribed_count - counts.matched_count,
        )
        for counts in mark_counts
    )


def _part_report(part_comparison: PartComparison) -> PartReport:
    event_counts = part_comparison.event_counts
    return PartReport(
        part_number=part_comparison.part_number,
        transcribed_part_name=part_comparison.transcribed_part_name,
        answer_key_part_name=part_comparison.answer_key_part_name,
        event_error_rate=event_counts.event_error_rate(),
        pitch_accuracy=event_counts.pitch_accuracy(),
        length_accuracy=event_counts.length_accuracy(),
    )


def _part_mapping_report(part_mapping: PartMappingComparison) -> PartMappingReport:
    return PartMappingReport(
        system_count=part_mapping.system_count,
        correctly_mapped_system_count=part_mapping.correctly_mapped_system_count(),
        wrongly_mapped_systems=tuple(
            _system_report(system) for system in part_mapping.wrongly_mapped_systems
        ),
    )


def _system_report(system: ComparedSystem) -> SystemReport:
    return SystemReport(page_number=system.page_number, system_number=system.system_number)


def _failed_sheet_report(*, sheet: FailedSheet, price: ModelPrice | None) -> FailedSheetReport:
    return FailedSheetReport(
        sheet_name=sheet.sheet_name,
        failure_reason=sheet.failure_reason,
        answer_key_event_count=sheet.answer_key_event_count,
        tokens_used=sheet.tokens_used,
        reading=reading_cost_summary(page_costs=sheet.page_costs, price=price),
    )


def _rate_or_none(*, part: int, whole: int) -> float | None:
    """`part / whole`, or `None` when there is nothing to divide by."""
    if whole == 0:
        return None
    return part / whole

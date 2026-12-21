"""The evaluation report: numbers per sheet and in total, as a JSON file and a printed table.

The report holds numbers only, plus the reader's provider, model, prompt version and schema
version, so two runs can be compared (docs/spec/modules/evaluation.md#report). Rates are `None`
("n/a" in the table) when there is nothing to divide by.

Totals pool the raw counts: a failed sheet adds its answer-key events to both the total edit
distance and the total events, and is left out of every other measure.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import assert_never

from pydantic import BaseModel, ConfigDict

from app.domain.jobs import JobFailureReason
from app.evaluation.sheet_evaluation import ComparedSheet, FailedSheet, SheetOutcome, SkippedSheet
from app.llm.client import LlmProvider

CHARACTERS_REPLACED_IN_FILE_NAMES = ("/", ":", " ")
FILE_NAME_REPLACEMENT = "-"
REPORT_FILE_SUFFIX = ".json"
NOT_AVAILABLE = "n/a"
FAILED_SHEET_EVENT_ERROR_RATE = 1.0
TABLE_COLUMN_WIDTHS = (24, 18, 13, 7, 7, 9, 6, 9)
"""Characters per column: sheet, result, event errors, pitch, length, measures, flags, tokens."""


class _ReportModel(BaseModel):
    """Base of the report file models: frozen, no unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class EvaluationRunInfo(_ReportModel):
    """What the pages were read with, and when the run started.

    Attributes:
        started_at: When the run started; part of the report's file name.
        provider: The AI provider, e.g. `openai`.
        model: The model that read the pages.
        prompt_version: The transcription prompt, e.g. `transcription/v2`.
        schema_version: The version of the AI output schema.
    """

    started_at: datetime
    provider: LlmProvider
    model: str
    prompt_version: str
    schema_version: int


class ComparedSheetReport(_ReportModel):
    """The numbers of one sheet that was read and compared."""

    sheet_name: str
    event_error_rate: float | None
    pitch_accuracy: float | None
    length_accuracy: float | None
    measure_count_difference: int
    flagged_issue_count: int
    tokens_used: int


class FailedSheetReport(_ReportModel):
    """A sheet the app could not read; it counts with an event error rate of 1."""

    sheet_name: str
    failure_reason: JobFailureReason
    answer_key_event_count: int
    tokens_used: int


class EvaluationTotals(_ReportModel):
    """The numbers over every compared and failed sheet; skipped sheets are left out.

    Attributes:
        event_error_rate: Total edit distance per total answer-key event.
        pitch_accuracy: Equal pitches per aligned note pair, pooled over compared sheets.
        length_accuracy: Equal lengths per aligned pair, pooled over compared sheets.
        measure_count_difference: Sum of the absolute measure count differences.
        flagged_issue_count: Sum of the rule check issues.
        tokens_used: Tokens of new AI calls, failed sheets included.
    """

    event_error_rate: float | None
    pitch_accuracy: float | None
    length_accuracy: float | None
    measure_count_difference: int
    flagged_issue_count: int
    tokens_used: int


class EvaluationReport(_ReportModel):
    """Everything one evaluation run writes to its JSON file."""

    run: EvaluationRunInfo
    compared_sheets: tuple[ComparedSheetReport, ...]
    failed_sheets: tuple[FailedSheetReport, ...]
    skipped_sheet_names: tuple[str, ...]
    totals: EvaluationTotals


def evaluation_report_from_outcomes(
    *, run: EvaluationRunInfo, outcomes: Sequence[SheetOutcome]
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
    return EvaluationReport(
        run=run,
        compared_sheets=tuple(_compared_sheet_report(sheet) for sheet in compared_sheets),
        failed_sheets=tuple(_failed_sheet_report(sheet) for sheet in failed_sheets),
        skipped_sheet_names=tuple(sheet.sheet_name for sheet in skipped_sheets),
        totals=evaluation_totals(compared_sheets=compared_sheets, failed_sheets=failed_sheets),
    )


def evaluation_totals(
    *, compared_sheets: Sequence[ComparedSheet], failed_sheets: Sequence[FailedSheet]
) -> EvaluationTotals:
    """Pool the raw counts of every compared and failed sheet."""
    comparisons = [sheet.comparison for sheet in compared_sheets]
    failed_event_count = sum(sheet.answer_key_event_count for sheet in failed_sheets)
    compared_edit_distance = sum(comparison.edit_distance for comparison in comparisons)
    compared_event_count = sum(comparison.answer_key_event_count for comparison in comparisons)
    total_edit_distance = compared_edit_distance + failed_event_count
    total_answer_key_events = compared_event_count + failed_event_count
    total_equal_pitches = sum(comparison.equal_pitch_count for comparison in comparisons)
    total_aligned_note_pairs = sum(comparison.aligned_note_pair_count for comparison in comparisons)
    total_equal_lengths = sum(comparison.equal_length_count for comparison in comparisons)
    total_aligned_pairs = sum(comparison.aligned_pair_count for comparison in comparisons)
    total_measure_count_difference = sum(
        abs(comparison.measure_count_difference) for comparison in comparisons
    )
    total_flagged_issues = sum(sheet.flagged_issue_count for sheet in compared_sheets)
    total_tokens_used = sum(sheet.tokens_used for sheet in [*compared_sheets, *failed_sheets])
    return EvaluationTotals(
        event_error_rate=_rate_or_none(part=total_edit_distance, whole=total_answer_key_events),
        pitch_accuracy=_rate_or_none(part=total_equal_pitches, whole=total_aligned_note_pairs),
        length_accuracy=_rate_or_none(part=total_equal_lengths, whole=total_aligned_pairs),
        measure_count_difference=total_measure_count_difference,
        flagged_issue_count=total_flagged_issues,
        tokens_used=total_tokens_used,
    )


def report_file_name(run: EvaluationRunInfo) -> str:
    """Name the report `<date>T<time>-<model>-<prompt version>.json`, safe as a file name.

    Seconds are kept, so runs started in the same minute get different files.
    """
    start_time_text = run.started_at.strftime("%Y-%m-%dT%H:%M:%S")
    name = f"{start_time_text}-{run.model}-{run.prompt_version}"
    for character in CHARACTERS_REPLACED_IN_FILE_NAMES:
        name = name.replace(character, FILE_NAME_REPLACEMENT)
    return name + REPORT_FILE_SUFFIX


def report_table_text(report: EvaluationReport) -> str:
    """Lay out the report as a plain-text table, one line per sheet and one for the totals."""
    header = _table_row(
        ("sheet", "result", "event errors", "pitch", "length", "measures", "flags", "tokens")
    )
    lines = [
        f"Model {report.run.model}, prompt {report.run.prompt_version}, "
        f"schema {report.run.schema_version}",
        header,
    ]
    lines.extend(_compared_sheet_row(sheet) for sheet in report.compared_sheets)
    lines.extend(_failed_sheet_row(sheet) for sheet in report.failed_sheets)
    lines.extend(_table_row((name, "skipped")) for name in report.skipped_sheet_names)
    lines.append(_totals_row(report.totals))
    return "\n".join(lines) + "\n"


def _compared_sheet_report(sheet: ComparedSheet) -> ComparedSheetReport:
    comparison = sheet.comparison
    return ComparedSheetReport(
        sheet_name=sheet.sheet_name,
        event_error_rate=comparison.event_error_rate(),
        pitch_accuracy=comparison.pitch_accuracy(),
        length_accuracy=comparison.length_accuracy(),
        measure_count_difference=comparison.measure_count_difference,
        flagged_issue_count=sheet.flagged_issue_count,
        tokens_used=sheet.tokens_used,
    )


def _failed_sheet_report(sheet: FailedSheet) -> FailedSheetReport:
    return FailedSheetReport(
        sheet_name=sheet.sheet_name,
        failure_reason=sheet.failure_reason,
        answer_key_event_count=sheet.answer_key_event_count,
        tokens_used=sheet.tokens_used,
    )


def _rate_or_none(*, part: int, whole: int) -> float | None:
    """`part / whole`, or `None` when there is nothing to divide by."""
    if whole == 0:
        return None
    return part / whole


def _rate_text(rate: float | None) -> str:
    if rate is None:
        return NOT_AVAILABLE
    return f"{rate:.3f}"


def _compared_sheet_row(sheet: ComparedSheetReport) -> str:
    return _table_row(
        (
            sheet.sheet_name,
            "compared",
            _rate_text(sheet.event_error_rate),
            _rate_text(sheet.pitch_accuracy),
            _rate_text(sheet.length_accuracy),
            f"{sheet.measure_count_difference:+d}",
            str(sheet.flagged_issue_count),
            str(sheet.tokens_used),
        )
    )


def _failed_sheet_row(sheet: FailedSheetReport) -> str:
    return _table_row(
        (
            sheet.sheet_name,
            sheet.failure_reason,
            _rate_text(FAILED_SHEET_EVENT_ERROR_RATE),
            "",
            "",
            "",
            "",
            str(sheet.tokens_used),
        )
    )


def _totals_row(totals: EvaluationTotals) -> str:
    return _table_row(
        (
            "TOTAL",
            "",
            _rate_text(totals.event_error_rate),
            _rate_text(totals.pitch_accuracy),
            _rate_text(totals.length_accuracy),
            str(totals.measure_count_difference),
            str(totals.flagged_issue_count),
            str(totals.tokens_used),
        )
    )


def _table_row(cells: Sequence[str]) -> str:
    """Pad each cell to its column's width, so the columns line up."""
    padded_cells = [
        cell.ljust(width) for cell, width in zip(cells, TABLE_COLUMN_WIDTHS, strict=False)
    ]
    return " ".join(padded_cells).rstrip()

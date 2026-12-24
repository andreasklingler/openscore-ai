"""The evaluation report as the table printed on the command line."""

from collections.abc import Sequence

from app.evaluation.reports.report_models import (
    ComparedSheetReport,
    EvaluationReport,
    EvaluationRunInfo,
    EvaluationTotals,
    FailedSheetReport,
    FlagCountsReport,
    FlagScoreReport,
    MarkReport,
    PartReport,
    PartTotals,
)
from app.evaluation.reports.survey_report import survey_lines
from app.evaluation.runs.reading_cost import ReadingCostSummary

NOT_AVAILABLE = "n/a"

PART_ROW_INDENT = "  "
"""Part lines are indented below the line of their sheet or of the totals."""

FAILED_SHEET_EVENT_ERROR_RATE = 1.0

TABLE_COLUMN_WIDTHS = (24, 18, 13, 7, 7, 9, 6, 9)
"""Characters per column: sheet, result, event errors, pitch, length, measures, flags, tokens."""

READING_TABLE_COLUMN_WIDTHS = (24, 6, 9, 9, 10)
"""Characters per column of the reading table: sheet, pages, seconds, tokens and cost per page."""

SECONDS_DECIMALS = 1

TOKENS_DECIMALS = 0

COST_DECIMALS = 4

READING_TABLE_TITLE = "Per page (stored answers keep the time and tokens of their first call)"


def report_table_text(report: EvaluationReport) -> str:
    """Lay out the report as plain text: the setup, then two tables with a line per sheet.

    The first table holds the reading quality, the second the reading time and cost per page;
    each ends with a line for the totals. In the first, sheets with several parts get a line
    per part below their own line, and so do the totals; a line below the totals tells on how
    many systems every part was mapped to the right staff, then one line per kind of mark how
    many were found.
    """
    header = _table_row(
        ("sheet", "result", "event errors", "pitch", "length", "measures", "flags", "tokens")
    )
    lines = [_setup_line(report.run), header]
    for compared_sheet in report.compared_sheets:
        lines.append(_compared_sheet_row(compared_sheet))
        lines.extend(_part_rows_of_sheet(compared_sheet))
    lines.extend(_failed_sheet_row(sheet) for sheet in report.failed_sheets)
    lines.extend(_table_row((name, "skipped")) for name in report.skipped_sheet_names)
    lines.append(_totals_row(report.totals))
    lines.extend(_part_rows_of_totals(report.totals))
    lines.append(_part_mapping_line(report.totals))
    lines.extend(_flag_lines(report.totals.flag_score))
    lines.extend(_mark_lines(report.totals.marks))
    lines.extend(survey_lines(report.totals.survey))
    if report.totals.corrected_bar_count > 0:
        lines.append(f"Bars corrected automatically: {report.totals.corrected_bar_count}")
    lines.append("")
    lines.extend(_reading_table_lines(report))
    return "\n".join(lines) + "\n"


def _setup_line(run: EvaluationRunInfo) -> str:
    """Name what the pages were read with; effort, temperature and price only when set."""
    setup_parts = [
        f"Model {run.model}",
        f"prompt {run.prompt_version}",
        f"schema {run.schema_version}",
    ]
    if run.reasoning_effort is not None:
        setup_parts.append(f"effort {run.reasoning_effort.value}")
    if run.temperature is not None:
        setup_parts.append(f"temperature {run.temperature}")
    if run.model_price is not None:
        setup_parts.append(
            f"price ${run.model_price.input_usd_per_million_tokens:g} in / "
            f"${run.model_price.output_usd_per_million_tokens:g} out per million tokens"
        )
    return ", ".join(setup_parts)


def _reading_table_lines(report: EvaluationReport) -> list[str]:
    """The reading time and cost table: a title, a header, a line per read sheet, the totals."""
    lines = [
        READING_TABLE_TITLE,
        _reading_table_row(("sheet", "pages", "seconds", "tokens", "cost USD")),
    ]
    lines.extend(
        _reading_row(sheet_name=sheet.sheet_name, reading=sheet.reading)
        for sheet in report.compared_sheets
    )
    lines.extend(
        _reading_row(sheet_name=sheet.sheet_name, reading=sheet.reading)
        for sheet in report.failed_sheets
    )
    lines.append(_reading_row(sheet_name="TOTAL", reading=report.totals.reading))
    return lines


def _reading_row(*, sheet_name: str, reading: ReadingCostSummary) -> str:
    return _reading_table_row(
        (
            sheet_name,
            str(reading.read_page_count),
            _number_text(value=reading.seconds_per_page, decimals=SECONDS_DECIMALS),
            _number_text(value=reading.tokens_per_page, decimals=TOKENS_DECIMALS),
            _number_text(value=reading.cost_per_page_usd, decimals=COST_DECIMALS),
        )
    )


def _number_text(*, value: float | None, decimals: int) -> str:
    if value is None:
        return NOT_AVAILABLE
    return f"{value:.{decimals}f}"


def _reading_table_row(cells: Sequence[str]) -> str:
    """Pad each cell to its column's width in the reading table."""
    padded_cells = [
        cell.ljust(width) for cell, width in zip(cells, READING_TABLE_COLUMN_WIDTHS, strict=True)
    ]
    return " ".join(padded_cells).rstrip()


def _flag_lines(flag_score: FlagScoreReport) -> list[str]:
    """The flag score of the totals, only when something was compared."""
    if flag_score.all_checks.read_event_count == 0:
        return []
    lines = [
        _flag_line(label="Flag score", counts=flag_score.all_checks),
        _flag_line(label="  note head check alone", counts=flag_score.note_head_check),
    ]
    if flag_score.part_sheet_check is not None:
        label = "  part sheets alone, on sheets that have them"
        lines.append(_flag_line(label=label, counts=flag_score.part_sheet_check))
    if flag_score.part_sheet_count or flag_score.unused_part_sheet_count:
        lines.append(
            f"Part sheets: {flag_score.part_sheet_count} compared, "
            f"{flag_score.unused_part_sheet_count} not used"
        )
    return lines


def _flag_line(*, label: str, counts: FlagCountsReport) -> str:
    false_flag_count = counts.flagged_event_count - counts.flagged_wrong_event_count
    return (
        f"{label}: {counts.flagged_wrong_event_count} of {counts.wrong_event_count} wrong "
        f"notes and rests flagged ({_rate_text(counts.flagged_wrong_rate)}), "
        f"{false_flag_count} of {counts.flagged_event_count} flags false "
        f"({_rate_text(counts.false_flag_rate)})"
    )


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


def _part_rows_of_sheet(sheet: ComparedSheetReport) -> list[str]:
    """One line per part, only for sheets with several parts."""
    if len(sheet.parts) <= 1:
        return []
    return [_part_row(label=_part_label(part), part=part) for part in sheet.parts]


def _part_rows_of_totals(totals: EvaluationTotals) -> list[str]:
    """One line per part number, only when some sheet has several parts."""
    if len(totals.parts) <= 1:
        return []
    return [
        _part_row(label=f"{PART_ROW_INDENT}part {part.part_number}", part=part)
        for part in totals.parts
    ]


def _part_label(part: PartReport) -> str:
    """`part 2 Alto`, named by the answer key, else by the transcription."""
    name = part.answer_key_part_name or part.transcribed_part_name or ""
    return f"{PART_ROW_INDENT}part {part.part_number} {name}".rstrip()


def _part_row(*, label: str, part: PartReport | PartTotals) -> str:
    return _table_row(
        (
            label,
            "",
            _rate_text(part.event_error_rate),
            _rate_text(part.pitch_accuracy),
            _rate_text(part.length_accuracy),
        )
    )


def _part_mapping_line(totals: EvaluationTotals) -> str:
    return (
        f"Part mapping right on {totals.correctly_mapped_system_count} "
        f"of {totals.system_count} systems"
    )


def _mark_lines(marks: tuple[MarkReport, ...]) -> list[str]:
    """One line per kind of mark, only when some sheet has marks."""
    return [
        f"Marks, {mark.category.value}: found {mark.found_count} of {mark.answer_key_count}, "
        f"{mark.extra_count} extra"
        for mark in marks
    ]


def _table_row(cells: Sequence[str]) -> str:
    """Pad each cell to its column's width, so the columns line up."""
    padded_cells = [
        cell.ljust(width) for cell, width in zip(cells, TABLE_COLUMN_WIDTHS, strict=False)
    ]
    return " ".join(padded_cells).rstrip()

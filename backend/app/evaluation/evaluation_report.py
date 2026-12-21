"""The evaluation report: numbers per sheet and in total, as a JSON file and a printed table.

The report holds numbers only, plus the reader's provider, model, prompt version and schema
version, so two runs can be compared (docs/spec/modules/evaluation.md#report). Rates are `None`
("n/a" in the table) when there is nothing to divide by.

Totals pool the raw counts: a failed sheet adds its answer-key events to both the total edit
distance and the total events, and is left out of every other measure. Each compared sheet
also gets its numbers per part, and the totals per part number pool the compared sheets only.
"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime
from typing import assert_never

from pydantic import BaseModel, ConfigDict

from app.domain.jobs import JobFailureReason
from app.domain.part_mapping_comparison import ComparedSystem, PartMappingComparison
from app.domain.score_comparison import EventCounts, PartComparison, sum_event_counts
from app.evaluation.sheet_evaluation import ComparedSheet, FailedSheet, SheetOutcome, SkippedSheet
from app.llm.client import LlmProvider

CHARACTERS_REPLACED_IN_FILE_NAMES = ("/", ":", " ")
FILE_NAME_REPLACEMENT = "-"
REPORT_FILE_SUFFIX = ".json"
NOT_AVAILABLE = "n/a"
PART_ROW_INDENT = "  "
"""Part lines are indented below the line of their sheet or of the totals."""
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


class PartReport(_ReportModel):
    """The numbers of one part position of a compared sheet.

    Attributes:
        part_number: The place of the part in score order, counted from 1.
        transcribed_part_name: The name the transcribed part got; `None` if the AI read fewer
            parts than the answer key holds.
        answer_key_part_name: The answer key's part name; `None` if the AI read more parts.
        event_error_rate: Edit distance per answer-key event of this part.
        pitch_accuracy: Equal pitches per aligned note pair of this part.
        length_accuracy: Equal lengths per aligned pair of this part.
    """

    part_number: int
    transcribed_part_name: str | None
    answer_key_part_name: str | None
    event_error_rate: float | None
    pitch_accuracy: float | None
    length_accuracy: float | None


class SystemReport(_ReportModel):
    """A system of the transcribed score, named by its page and its place on the page.

    Attributes:
        page_number: The page, counted from 1.
        system_number: The system on the page, from the top; `None` for a reading without
            system numbers, where the page counts as one system.
    """

    page_number: int
    system_number: int | None


class PartMappingReport(_ReportModel):
    """Whether every part was read from the right staff, system by system.

    Attributes:
        system_count: The systems of the transcribed score.
        correctly_mapped_system_count: Systems where every part is mapped to the right staff.
        wrongly_mapped_systems: The other systems, for a look at the sheet.
    """

    system_count: int
    correctly_mapped_system_count: int
    wrongly_mapped_systems: tuple[SystemReport, ...]


class ComparedSheetReport(_ReportModel):
    """The numbers of one sheet that was read and compared, in total and per part."""

    sheet_name: str
    event_error_rate: float | None
    pitch_accuracy: float | None
    length_accuracy: float | None
    measure_count_difference: int
    flagged_issue_count: int
    tokens_used: int
    parts: tuple[PartReport, ...]
    part_mapping: PartMappingReport


class PartTotals(_ReportModel):
    """The numbers of one part number, pooled over the compared sheets.

    Failed sheets are left out: they have no parts. With SATB answer keys, part 1 is the
    soprano on every sheet, so these give the accuracy per voice.

    Attributes:
        part_number: The place of the part in score order, counted from 1.
        event_error_rate: Total edit distance per total answer-key event of this part number.
        pitch_accuracy: Equal pitches per aligned note pair, pooled.
        length_accuracy: Equal lengths per aligned pair, pooled.
    """

    part_number: int
    event_error_rate: float | None
    pitch_accuracy: float | None
    length_accuracy: float | None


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
        system_count: Systems of all compared sheets.
        correctly_mapped_system_count: Systems where every part is mapped to the right staff.
        parts: The numbers per part number, over the compared sheets.
    """

    event_error_rate: float | None
    pitch_accuracy: float | None
    length_accuracy: float | None
    measure_count_difference: int
    flagged_issue_count: int
    tokens_used: int
    system_count: int
    correctly_mapped_system_count: int
    parts: tuple[PartTotals, ...]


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
    compared_counts = sum_event_counts(sheet.comparison.event_counts() for sheet in compared_sheets)
    failed_event_count = sum(sheet.answer_key_event_count for sheet in failed_sheets)
    total_edit_distance = compared_counts.edit_distance + failed_event_count
    total_answer_key_events = compared_counts.answer_key_event_count + failed_event_count
    total_measure_count_difference = sum(
        abs(sheet.comparison.measure_count_difference) for sheet in compared_sheets
    )
    total_flagged_issues = sum(sheet.flagged_issue_count for sheet in compared_sheets)
    total_tokens_used = sum(sheet.tokens_used for sheet in [*compared_sheets, *failed_sheets])
    part_mappings = [sheet.part_mapping for sheet in compared_sheets]
    return EvaluationTotals(
        event_error_rate=_rate_or_none(part=total_edit_distance, whole=total_answer_key_events),
        pitch_accuracy=compared_counts.pitch_accuracy(),
        length_accuracy=compared_counts.length_accuracy(),
        measure_count_difference=total_measure_count_difference,
        flagged_issue_count=total_flagged_issues,
        tokens_used=total_tokens_used,
        system_count=sum(part_mapping.system_count for part_mapping in part_mappings),
        correctly_mapped_system_count=sum(
            part_mapping.correctly_mapped_system_count() for part_mapping in part_mappings
        ),
        parts=_part_totals(compared_sheets),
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
    """Name the report `<date>T<time>-<model>-<prompt version>.json`, safe as a file name.

    Seconds are kept, so runs started in the same minute get different files.
    """
    start_time_text = run.started_at.strftime("%Y-%m-%dT%H:%M:%S")
    name = f"{start_time_text}-{run.model}-{run.prompt_version}"
    for character in CHARACTERS_REPLACED_IN_FILE_NAMES:
        name = name.replace(character, FILE_NAME_REPLACEMENT)
    return name + REPORT_FILE_SUFFIX


def report_table_text(report: EvaluationReport) -> str:
    """Lay out the report as a plain-text table, one line per sheet and one for the totals.

    Sheets with several parts get a line per part below their own line, and so do the totals.
    The last line tells on how many systems every part was mapped to the right staff.
    """
    header = _table_row(
        ("sheet", "result", "event errors", "pitch", "length", "measures", "flags", "tokens")
    )
    lines = [
        f"Model {report.run.model}, prompt {report.run.prompt_version}, "
        f"schema {report.run.schema_version}",
        header,
    ]
    for compared_sheet in report.compared_sheets:
        lines.append(_compared_sheet_row(compared_sheet))
        lines.extend(_part_rows_of_sheet(compared_sheet))
    lines.extend(_failed_sheet_row(sheet) for sheet in report.failed_sheets)
    lines.extend(_table_row((name, "skipped")) for name in report.skipped_sheet_names)
    lines.append(_totals_row(report.totals))
    lines.extend(_part_rows_of_totals(report.totals))
    lines.append(_part_mapping_line(report.totals))
    return "\n".join(lines) + "\n"


def _compared_sheet_report(sheet: ComparedSheet) -> ComparedSheetReport:
    comparison = sheet.comparison
    event_counts = comparison.event_counts()
    return ComparedSheetReport(
        sheet_name=sheet.sheet_name,
        event_error_rate=event_counts.event_error_rate(),
        pitch_accuracy=event_counts.pitch_accuracy(),
        length_accuracy=event_counts.length_accuracy(),
        measure_count_difference=comparison.measure_count_difference,
        flagged_issue_count=sheet.flagged_issue_count,
        tokens_used=sheet.tokens_used,
        parts=tuple(
            _part_report(part_comparison) for part_comparison in comparison.part_comparisons
        ),
        part_mapping=_part_mapping_report(sheet.part_mapping),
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


def _table_row(cells: Sequence[str]) -> str:
    """Pad each cell to its column's width, so the columns line up."""
    padded_cells = [
        cell.ljust(width) for cell, width in zip(cells, TABLE_COLUMN_WIDTHS, strict=False)
    ]
    return " ".join(padded_cells).rstrip()

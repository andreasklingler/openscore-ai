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
from datetime import datetime
from typing import assert_never

from pydantic import BaseModel, ConfigDict

from app.core.config import (
    ModelPrice,
)
from app.domain.comparison.flags import (
    FlagCounts,
    FlagScore,
    sum_flag_counts,
    sum_flag_scores,
)
from app.domain.comparison.mark_comparison import (
    MarkCategory,
    MarkCounts,
    sum_mark_counts,
)
from app.domain.comparison.part_mapping_comparison import (
    ComparedSystem,
    PartMappingComparison,
)
from app.domain.comparison.score_comparison import (
    EventCounts,
    PartComparison,
    sum_event_counts,
)
from app.domain.jobs.job import (
    JobFailureReason,
)
from app.evaluation.reports.survey_report import (
    SurveyReport,
    SurveyTotals,
    survey_lines,
    survey_report,
    survey_totals,
)
from app.evaluation.runs.reading_cost import (
    ReadingCostSummary,
    reading_cost_summary,
)
from app.evaluation.runs.sheet_evaluation import (
    ComparedSheet,
    FailedSheet,
    SheetOutcome,
    SkippedSheet,
)
from app.llm.calls.client import (
    LlmProvider,
    ReasoningEffort,
)

CHARACTERS_REPLACED_IN_FILE_NAMES = ("/", ":", " ")
FILE_NAME_REPLACEMENT = "-"
REPORT_FILE_SUFFIX = ".json"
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


class _ReportModel(BaseModel):
    """Base of the report file models: frozen, no unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class EvaluationRunInfo(_ReportModel):
    """What the pages were read with, and when the run started.

    Attributes:
        started_at: When the run started; part of the report's file name.
        provider: The AI provider, e.g. `openai`.
        model: The model that read the pages.
        prompt_version: The transcription prompt, e.g. `transcription/v3`.
        schema_version: The version of the AI output schema.
        reasoning_effort: The reasoning effort sent, or None when it was left out of the call
            (the model's default applies).
        temperature: The temperature sent, or None when it was left out of the call.
        model_price: The model's price from the settings that the costs were figured with, or
            None when the settings have none for the model.
        read_number: Which read of a repeated run this is, counted from 1.
        survey_model: The model that surveyed the sheets.
        survey_reasoning_effort: The reasoning effort sent with the survey, if any.
    """

    started_at: datetime
    provider: LlmProvider
    model: str
    prompt_version: str
    schema_version: int
    reasoning_effort: ReasoningEffort | None = None
    temperature: float | None = None
    model_price: ModelPrice | None = None
    read_number: int = 1
    survey_model: str | None = None
    survey_reasoning_effort: str | None = None


class MarkReport(_ReportModel):
    """How many marks of one kind were found.

    Attributes:
        category: The kind of mark, e.g. dynamics or slurs.
        found_count: Marks of the answer key that the AI read at the right place.
        answer_key_count: Marks of this kind in the answer key.
        extra_count: Marks the AI read that the answer key does not hold there.
    """

    category: MarkCategory
    found_count: int
    answer_key_count: int
    extra_count: int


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
        system_number: The system on the page, from the top; `None` when the
            score has no system numbers, so the page counts as one system.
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


class FlagCountsReport(_ReportModel):
    """How well flags fit the wrong notes and rests; see `FlagCounts`. Rates are None for n/a."""

    read_event_count: int = 0
    wrong_event_count: int = 0
    flagged_event_count: int = 0
    flagged_wrong_event_count: int = 0
    flagged_wrong_rate: float | None = None
    false_flag_rate: float | None = None


class FlagScoreReport(_ReportModel):
    """The flag score of the whole review and of the note head check alone."""

    all_checks: FlagCountsReport = FlagCountsReport()
    note_head_check: FlagCountsReport = FlagCountsReport()
    part_sheet_check: FlagCountsReport | None = None
    """Only where part sheets were compared."""
    part_sheet_count: int = 0
    """Part sheets compared with their sheet's score."""
    unused_part_sheet_count: int = 0
    """Part sheets that could not be read or matched to a part."""


class ComparedSheetReport(_ReportModel):
    """The numbers of one sheet that was read and compared, in total and per part."""

    sheet_name: str
    event_error_rate: float | None
    pitch_accuracy: float | None
    length_accuracy: float | None
    measure_count_difference: int
    flagged_issue_count: int
    corrected_bar_count: int = 0
    tokens_used: int
    reading: ReadingCostSummary
    parts: tuple[PartReport, ...]
    part_mapping: PartMappingReport
    marks: tuple[MarkReport, ...] = ()
    flag_score: FlagScoreReport = FlagScoreReport()
    survey: SurveyReport | None = None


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
    reading: ReadingCostSummary


class EvaluationTotals(_ReportModel):
    """The numbers over every compared and failed sheet; skipped sheets are left out.

    Attributes:
        event_error_rate: Total edit distance per total answer-key event.
        pitch_accuracy: Equal pitches per aligned note pair, pooled over compared sheets.
        length_accuracy: Equal lengths per aligned pair, pooled over compared sheets.
        measure_count_difference: Sum of the absolute measure count differences.
        flagged_issue_count: Sum of the rule check issues.
        tokens_used: Tokens of new AI calls, failed sheets included.
        reading: Reading time, tokens and cost per page, pooled over every read page of the
            compared and failed sheets.
        system_count: Systems of all compared sheets.
        correctly_mapped_system_count: Systems where every part is mapped to the right staff.
        parts: The numbers per part number, over the compared sheets.
        marks: The mark counts per kind, over the compared sheets; failed sheets are left out.
    """

    event_error_rate: float | None
    pitch_accuracy: float | None
    length_accuracy: float | None
    measure_count_difference: int
    flagged_issue_count: int
    corrected_bar_count: int = 0
    tokens_used: int
    reading: ReadingCostSummary
    system_count: int
    correctly_mapped_system_count: int
    parts: tuple[PartTotals, ...]
    marks: tuple[MarkReport, ...] = ()
    flag_score: FlagScoreReport = FlagScoreReport()
    survey: SurveyTotals = SurveyTotals()


class EvaluationReport(_ReportModel):
    """Everything one evaluation run writes to its JSON file."""

    run: EvaluationRunInfo
    compared_sheets: tuple[ComparedSheetReport, ...]
    failed_sheets: tuple[FailedSheetReport, ...]
    skipped_sheet_names: tuple[str, ...]
    totals: EvaluationTotals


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

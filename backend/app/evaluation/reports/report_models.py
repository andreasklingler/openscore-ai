"""The shape of the evaluation report, as it is written to its JSON file."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.core.config import ModelPrice
from app.domain.comparison.mark_comparison import MarkCategory
from app.domain.jobs.job import JobFailureReason
from app.evaluation.reports.survey_report import SurveyReport, SurveyTotals
from app.evaluation.runs.reading_cost import ReadingCostSummary
from app.llm.calls.client import LlmProvider, ReasoningEffort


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

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from app.core.config import ModelPrice
from app.domain.comparison.event_counts import EventCounts, PartComparison, ScoreComparison
from app.domain.comparison.part_mapping_comparison import ComparedSystem, PartMappingComparison
from app.domain.jobs.job import JobFailureReason
from app.evaluation.reports.evaluation_report import (
    evaluation_report_from_outcomes,
)
from app.evaluation.reports.report_models import EvaluationRunInfo
from app.evaluation.reports.report_table import report_table_text
from app.evaluation.runs.sheet_evaluation import ComparedSheet, FailedSheet, SkippedSheet
from app.llm.calls.client import LlmProvider, ReasoningEffort
from app.services.reading.transcription.transcription_types import PageReadingCost

RUN = EvaluationRunInfo(
    started_at=datetime(2026, 12, 21, 18, 4, 5, tzinfo=UTC),
    provider=LlmProvider.OPENAI,
    model="gpt 6/sol",
    prompt_version="transcription/v2",
    schema_version=2,
)


ONE_RIGHT_SYSTEM = PartMappingComparison(system_count=1, wrongly_mapped_systems=())


def compared_sheet(
    *, sheet_name: str, comparison: ScoreComparison, flagged_issue_count: int = 0
) -> ComparedSheet:
    return ComparedSheet(
        sheet_name=sheet_name,
        comparison=comparison,
        part_mapping=ONE_RIGHT_SYSTEM,
        flagged_issue_count=flagged_issue_count,
        tokens_used=100,
    )


def one_part_comparison(
    *, event_counts: EventCounts, measure_count_difference: int
) -> ScoreComparison:
    part_comparison = PartComparison(
        part_number=1,
        transcribed_part_name="Melody",
        answer_key_part_name="Melody",
        event_counts=event_counts,
    )
    return ScoreComparison(
        part_comparisons=(part_comparison,),
        measure_count_difference=measure_count_difference,
    )


WALTZ = compared_sheet(
    sheet_name="waltz",
    comparison=one_part_comparison(
        event_counts=EventCounts(
            edit_distance=2,
            answer_key_event_count=10,
            aligned_pair_count=9,
            equal_length_count=9,
            aligned_note_pair_count=8,
            equal_pitch_count=6,
        ),
        measure_count_difference=-1,
    ),
    flagged_issue_count=3,
)
ANTHEM = compared_sheet(
    sheet_name="anthem",
    comparison=one_part_comparison(
        event_counts=EventCounts(
            edit_distance=0,
            answer_key_event_count=20,
            aligned_pair_count=20,
            equal_length_count=19,
            aligned_note_pair_count=12,
            equal_pitch_count=12,
        ),
        measure_count_difference=2,
    ),
    flagged_issue_count=1,
)
SMUDGED = FailedSheet(
    sheet_name="smudged",
    failure_reason=JobFailureReason.ALL_PAGES_FAILED,
    answer_key_event_count=10,
    tokens_used=50,
)
CHORDS = SkippedSheet(sheet_name="chords", problem="measure 2 holds a chord")


def test_totals_pool_the_counts_and_count_failed_sheets_as_all_wrong() -> None:
    report = evaluation_report_from_outcomes(run=RUN, outcomes=[WALTZ, ANTHEM, SMUDGED, CHORDS])

    totals = report.totals
    # (2 + 0 + 10) errors over (10 + 20 + 10) answer-key events.
    assert totals.event_error_rate == 12 / 40
    assert totals.pitch_accuracy == 18 / 20
    assert totals.length_accuracy == 28 / 29
    assert totals.measure_count_difference == 3
    assert totals.flagged_issue_count == 4
    assert totals.tokens_used == 250


def test_the_report_lists_each_sheet_by_its_outcome() -> None:
    report = evaluation_report_from_outcomes(run=RUN, outcomes=[WALTZ, SMUDGED, CHORDS])

    assert [sheet.sheet_name for sheet in report.compared_sheets] == ["waltz"]
    assert report.compared_sheets[0].event_error_rate == 0.2
    assert report.compared_sheets[0].pitch_accuracy == 0.75
    assert report.compared_sheets[0].measure_count_difference == -1
    assert [sheet.failure_reason for sheet in report.failed_sheets] == ["all_pages_failed"]
    assert report.skipped_sheet_names == ("chords",)


def test_the_table_has_a_line_per_sheet_and_one_for_the_totals() -> None:
    report = evaluation_report_from_outcomes(run=RUN, outcomes=[WALTZ, SMUDGED, CHORDS])

    lines = report_table_text(report).splitlines()

    assert lines[0] == "Model gpt 6/sol, prompt transcription/v2, schema 2"
    assert lines[2].split() == ["waltz", "compared", "0.200", "0.750", "1.000", "-1", "3", "100"]
    assert lines[3].split() == ["smudged", "all_pages_failed", "1.000", "50"]
    assert lines[4].split() == ["chords", "skipped"]
    assert lines[5].split() == ["TOTAL", "0.600", "0.750", "1.000", "1", "3", "150"]


SOPRANO_COUNTS = EventCounts(
    edit_distance=1,
    answer_key_event_count=4,
    aligned_pair_count=4,
    equal_length_count=4,
    aligned_note_pair_count=4,
    equal_pitch_count=3,
)
ALTO_COUNTS = EventCounts(
    edit_distance=4,
    answer_key_event_count=4,
    aligned_pair_count=0,
    equal_length_count=0,
    aligned_note_pair_count=0,
    equal_pitch_count=0,
)
SWAPPED_SYSTEM = ComparedSystem(page_number=2, system_number=1, measure_indexes=(4, 5))
CHORALE = ComparedSheet(
    sheet_name="chorale",
    comparison=ScoreComparison(
        part_comparisons=(
            PartComparison(
                part_number=1,
                transcribed_part_name="Sopran",
                answer_key_part_name="Soprano",
                event_counts=SOPRANO_COUNTS,
            ),
            PartComparison(
                part_number=2,
                transcribed_part_name=None,
                answer_key_part_name="Alto",
                event_counts=ALTO_COUNTS,
            ),
        ),
        measure_count_difference=0,
    ),
    part_mapping=PartMappingComparison(system_count=3, wrongly_mapped_systems=(SWAPPED_SYSTEM,)),
    flagged_issue_count=0,
    tokens_used=10,
)


def test_a_sheet_report_holds_its_numbers_per_part_and_its_part_mapping() -> None:
    report = evaluation_report_from_outcomes(run=RUN, outcomes=[CHORALE])

    [chorale] = report.compared_sheets
    soprano, alto = chorale.parts
    assert (soprano.transcribed_part_name, soprano.answer_key_part_name) == ("Sopran", "Soprano")
    assert soprano.pitch_accuracy == 0.75
    assert alto.transcribed_part_name is None
    assert alto.event_error_rate == 1.0
    assert alto.pitch_accuracy is None
    assert chorale.part_mapping.system_count == 3
    assert chorale.part_mapping.correctly_mapped_system_count == 2
    [swapped] = chorale.part_mapping.wrongly_mapped_systems
    assert (swapped.page_number, swapped.system_number) == (2, 1)


PRICE = ModelPrice(input_usd_per_million_tokens=2, output_usd_per_million_tokens=10)
TIMED_RUN = RUN.model_copy(
    update={
        "model": "gpt-6.2-sol",
        "reasoning_effort": ReasoningEffort.LOW,
        "temperature": 0.0,
        "model_price": PRICE,
    }
)


def page_cost(*, page_number: int, call_duration_seconds: float) -> PageReadingCost:
    return PageReadingCost(
        page_number=page_number,
        input_tokens=1_000,
        output_tokens=3_000,
        call_duration_seconds=call_duration_seconds,
        from_stored_result=False,
    )


TIMED_WALTZ = replace(
    WALTZ,
    page_costs=(
        page_cost(page_number=1, call_duration_seconds=30.0),
        page_cost(page_number=2, call_duration_seconds=50.0),
    ),
)
TIMED_SMUDGED = replace(SMUDGED, page_costs=(page_cost(page_number=1, call_duration_seconds=20.0),))


def test_each_sheet_and_the_totals_report_time_tokens_and_cost_per_page() -> None:
    report = evaluation_report_from_outcomes(
        run=TIMED_RUN, outcomes=[TIMED_WALTZ, TIMED_SMUDGED, CHORDS]
    )

    waltz_reading = report.compared_sheets[0].reading
    assert waltz_reading.read_page_count == 2
    assert waltz_reading.seconds_per_page == 40.0
    assert waltz_reading.cost_per_page_usd == pytest.approx(0.032)
    assert report.failed_sheets[0].reading.seconds_per_page == 20.0
    totals_reading = report.totals.reading
    assert totals_reading.read_page_count == 3
    assert totals_reading.seconds_per_page == pytest.approx(100 / 3)
    assert totals_reading.tokens_per_page == 4_000

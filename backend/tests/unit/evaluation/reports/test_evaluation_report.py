from dataclasses import replace
from datetime import UTC, datetime

import pytest

from app.core.config import (
    ModelPrice,
)
from app.domain.comparison.mark_comparison import (
    MarkCategory,
    MarkCounts,
)
from app.domain.comparison.part_mapping_comparison import (
    ComparedSystem,
    PartMappingComparison,
)
from app.domain.comparison.score_comparison import (
    EventCounts,
    PartComparison,
    ScoreComparison,
)
from app.domain.jobs.job import (
    JobFailureReason,
)
from app.evaluation.reports.evaluation_report import (
    EvaluationRunInfo,
    MarkReport,
    evaluation_report_from_outcomes,
    report_file_name,
    report_table_text,
)
from app.evaluation.runs.sheet_evaluation import (
    ComparedSheet,
    FailedSheet,
    SkippedSheet,
)
from app.llm.calls.client import (
    LlmProvider,
    ReasoningEffort,
)
from app.services.reading.sheet_transcription import (
    PageReadingCost,
)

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


def test_rates_without_anything_to_divide_by_are_not_available() -> None:
    report = evaluation_report_from_outcomes(run=RUN, outcomes=[CHORDS])

    assert report.totals.event_error_rate is None
    assert report.totals.pitch_accuracy is None
    assert report.totals.length_accuracy is None
    assert "TOTAL" in report_table_text(report)
    assert "n/a" in report_table_text(report)


def test_the_report_file_name_holds_start_model_and_prompt_without_unsafe_characters() -> None:
    assert report_file_name(RUN) == "2026-12-21T18-04-05-gpt-6-sol-transcription-v2.json"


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


def test_totals_pool_each_part_number_and_the_part_mapping_over_compared_sheets() -> None:
    report = evaluation_report_from_outcomes(run=RUN, outcomes=[WALTZ, CHORALE, SMUDGED])

    totals = report.totals
    first_part, second_part = totals.parts
    # Part 1: waltz's melody (6 of 8 pitches) and chorale's soprano (3 of 4).
    assert first_part.part_number == 1
    assert first_part.pitch_accuracy == 9 / 12
    assert first_part.event_error_rate == 3 / 14
    assert second_part.event_error_rate == 1.0
    assert totals.system_count == 4
    assert totals.correctly_mapped_system_count == 3


def test_the_table_has_a_line_per_part_below_a_sheet_with_several_parts() -> None:
    report = evaluation_report_from_outcomes(run=RUN, outcomes=[WALTZ, CHORALE])

    lines = report_table_text(report).splitlines()

    assert lines[2].split()[0] == "waltz"
    assert lines[3].split()[0] == "chorale"
    assert lines[4].split() == ["part", "1", "Soprano", "0.250", "0.750", "1.000"]
    assert lines[5].split() == ["part", "2", "Alto", "1.000", "n/a", "n/a"]
    assert lines[6].split()[0] == "TOTAL"
    assert lines[7].split() == ["part", "1", "0.214", "0.750", "1.000"]
    assert lines[8].split() == ["part", "2", "1.000", "n/a", "n/a"]
    assert lines[9] == "Part mapping right on 3 of 4 systems"


def test_the_table_has_no_part_lines_when_every_sheet_has_one_part() -> None:
    report = evaluation_report_from_outcomes(run=RUN, outcomes=[WALTZ])

    lines = report_table_text(report).splitlines()

    assert lines[3].split()[0] == "TOTAL"
    assert lines[4] == "Part mapping right on 1 of 1 systems"


def test_a_part_only_the_ai_read_is_named_by_its_transcribed_name() -> None:
    extra_part = PartComparison(
        part_number=2,
        transcribed_part_name="Tenor",
        answer_key_part_name=None,
        event_counts=ALTO_COUNTS,
    )
    unnamed_part = replace(extra_part, part_number=3, transcribed_part_name="")
    first_part = CHORALE.comparison.part_comparisons[0]
    comparison = ScoreComparison(
        part_comparisons=(first_part, extra_part, unnamed_part), measure_count_difference=0
    )
    sheet = replace(CHORALE, comparison=comparison)

    lines = report_table_text(evaluation_report_from_outcomes(run=RUN, outcomes=[sheet]))

    assert lines.splitlines()[4].split()[:3] == ["part", "2", "Tenor"]
    assert lines.splitlines()[5].split()[:3] == ["part", "3", "1.000"]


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


def test_the_file_name_names_the_reasoning_effort_when_one_was_sent() -> None:
    assert report_file_name(TIMED_RUN) == (
        "2026-12-21T18-04-05-gpt-6.2-sol-low-transcription-v2.json"
    )


def test_the_table_names_the_setup_and_lists_time_and_cost_per_page() -> None:
    report = evaluation_report_from_outcomes(run=TIMED_RUN, outcomes=[TIMED_WALTZ, TIMED_SMUDGED])

    lines = report_table_text(report).splitlines()

    assert lines[0] == (
        "Model gpt-6.2-sol, prompt transcription/v2, schema 2, effort low, temperature 0.0, "
        "price $2 in / $10 out per million tokens"
    )
    reading_table_start = lines.index("") + 1
    assert lines[reading_table_start + 1].split() == [
        "sheet",
        "pages",
        "seconds",
        "tokens",
        "cost",
        "USD",
    ]
    assert lines[reading_table_start + 2].split() == ["waltz", "2", "40.0", "4000", "0.0320"]
    assert lines[reading_table_start + 3].split() == ["smudged", "1", "20.0", "4000", "0.0320"]
    assert lines[reading_table_start + 4].split() == ["TOTAL", "3", "33.3", "4000", "0.0320"]


def test_the_table_shows_unknown_time_and_cost_as_not_available() -> None:
    report = evaluation_report_from_outcomes(run=RUN, outcomes=[WALTZ])

    last_line = report_table_text(report).splitlines()[-1]

    assert last_line.split() == ["TOTAL", "0", "n/a", "n/a", "n/a"]


def sheet_with_slurs(*, sheet_name: str, counts: tuple[int, int, int]) -> ComparedSheet:
    """A sheet with that many matched, transcribed and answer-key slurs."""
    matched_count, transcribed_count, answer_key_count = counts
    slurs = MarkCounts(
        category=MarkCategory.SLUR,
        matched_count=matched_count,
        transcribed_count=transcribed_count,
        answer_key_count=answer_key_count,
    )
    (part_comparison,) = WALTZ.comparison.part_comparisons
    comparison = replace(
        WALTZ.comparison, part_comparisons=(replace(part_comparison, mark_counts=(slurs,)),)
    )
    return compared_sheet(sheet_name=sheet_name, comparison=comparison)


def test_the_report_counts_marks_per_sheet_and_pools_them_over_compared_sheets() -> None:
    failed = FailedSheet(
        sheet_name="torn",
        failure_reason=JobFailureReason.ALL_PAGES_FAILED,
        answer_key_event_count=5,
        tokens_used=0,
    )
    outcomes = [
        sheet_with_slurs(sheet_name="a", counts=(2, 3, 4)),
        sheet_with_slurs(sheet_name="b", counts=(1, 1, 2)),
        failed,
    ]

    report = evaluation_report_from_outcomes(run=RUN, outcomes=outcomes)

    assert report.compared_sheets[0].marks == (
        MarkReport(category=MarkCategory.SLUR, found_count=2, answer_key_count=4, extra_count=1),
    )
    assert report.totals.marks == (
        MarkReport(category=MarkCategory.SLUR, found_count=3, answer_key_count=6, extra_count=1),
    )
    assert "Marks, slur: found 3 of 6, 1 extra" in report_table_text(report).splitlines()

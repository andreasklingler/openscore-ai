from dataclasses import replace
from fractions import Fraction

from app.domain.comparison.compared_score import (
    ComparedEvent,
    ComparedEventKind,
    ComparedPart,
    ComparedScore,
    ComparedVoiceInMeasure,
    ComparedVoiceLine,
    compared_score_from_score,
)
from app.domain.comparison.event_counts import (
    EventCounts,
    PartComparison,
    ScoreComparison,
)
from app.domain.comparison.flags import FlagCounts, FlagSource
from app.domain.comparison.score_comparison import compare_scores
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part, Score
from tests.unit.domain.sample_elements import MIDDLE_C, sample_measure, sample_note, sample_rest

QUARTER_LENGTH = Fraction(1, 4)
HALF_LENGTH = Fraction(1, 2)
C4 = Pitch(step=Step.C, alteration=0, octave=4)
D4 = Pitch(step=Step.D, alteration=0, octave=4)
E4 = Pitch(step=Step.E, alteration=0, octave=4)
F_SHARP_4 = Pitch(step=Step.F, alteration=1, octave=4)

QUARTER_C4 = ComparedEvent(kind=ComparedEventKind.NOTE, pitch=C4, length=QUARTER_LENGTH)
QUARTER_D4 = ComparedEvent(kind=ComparedEventKind.NOTE, pitch=D4, length=QUARTER_LENGTH)
QUARTER_E4 = ComparedEvent(kind=ComparedEventKind.NOTE, pitch=E4, length=QUARTER_LENGTH)
HALF_D4 = ComparedEvent(kind=ComparedEventKind.NOTE, pitch=D4, length=HALF_LENGTH)
QUARTER_REST = ComparedEvent(kind=ComparedEventKind.REST, pitch=None, length=QUARTER_LENGTH)


def _voice_line(*, voice_number: int, events: tuple[ComparedEvent, ...]) -> ComparedVoiceLine:
    """A voice line with all its events in the first measure."""
    voice_in_measure = ComparedVoiceInMeasure(measure_index=0, events=events)
    return ComparedVoiceLine(voice_number=voice_number, measures=(voice_in_measure,))


def _one_line_part(*events: ComparedEvent) -> ComparedPart:
    return ComparedPart(name="Melody", voice_lines=(_voice_line(voice_number=1, events=events),))


def _one_line_score(*events: ComparedEvent) -> ComparedScore:
    return ComparedScore(measure_count=1, parts=(_one_line_part(*events),))


def _score_of_parts(*parts: ComparedPart) -> ComparedScore:
    return ComparedScore(measure_count=1, parts=parts)


# ComparedEvent, ComparedVoiceLine, ComparedPart, ComparedScore


# compared_score_from_score


def _score_of_measures(*measures: Measure) -> Score:
    part = Part(element_id=element_id_from_text("P1"), name="Melody", measures=measures)
    return Score(parts=(part,))


def test_compared_score_from_score_keeps_pitch_and_written_length_of_notes_and_rests() -> None:
    note = replace(sample_note("P1-pg1-m1-v1-e1"), pitch=F_SHARP_4)
    rest = sample_rest("P1-pg1-m1-v1-e2")
    measure = replace(
        sample_measure(element_id="P1-pg1-m1", index=0),
        voices=(Voice(voice_number=1, events=(note, rest)),),
    )

    compared_score = compared_score_from_score(_score_of_measures(measure))

    expected_note = ComparedEvent(
        kind=ComparedEventKind.NOTE, pitch=F_SHARP_4, length=QUARTER_LENGTH
    )
    expected_line = _voice_line(voice_number=1, events=(expected_note, QUARTER_REST))
    expected_part = ComparedPart(name="Melody", voice_lines=(expected_line,))
    assert compared_score == ComparedScore(measure_count=1, parts=(expected_part,))


def test_compared_score_from_score_joins_measures_and_keeps_tied_notes_separate() -> None:
    tied_note = replace(sample_note("P1-pg1-m1-v1-e1"), tied_to_next=True)
    first_measure = replace(
        sample_measure(element_id="P1-pg1-m1", index=0),
        voices=(Voice(voice_number=1, events=(tied_note,)),),
    )
    second_measure = sample_measure(element_id="P1-pg1-m2", index=1)

    compared_score = compared_score_from_score(_score_of_measures(first_measure, second_measure))

    middle_c = ComparedEvent(kind=ComparedEventKind.NOTE, pitch=MIDDLE_C, length=QUARTER_LENGTH)
    expected_line = ComparedVoiceLine(
        voice_number=1,
        measures=(
            ComparedVoiceInMeasure(measure_index=0, events=(middle_c,)),
            ComparedVoiceInMeasure(measure_index=1, events=(middle_c,)),
        ),
    )
    expected_part = ComparedPart(name="Melody", voice_lines=(expected_line,))
    assert compared_score == ComparedScore(measure_count=2, parts=(expected_part,))


# compare_scores


def test_compare_scores_of_equal_scores_is_perfect() -> None:
    score = _one_line_score(QUARTER_C4, QUARTER_REST, HALF_D4)

    comparison = compare_scores(transcribed=score, answer_key=score)

    expected_counts = EventCounts(
        edit_distance=0,
        answer_key_event_count=3,
        aligned_pair_count=3,
        equal_length_count=3,
        aligned_note_pair_count=2,
        equal_pitch_count=2,
    )
    expected_part_comparison = PartComparison(
        part_number=1,
        transcribed_part_name="Melody",
        answer_key_part_name="Melody",
        event_counts=expected_counts,
    )
    assert comparison.event_counts() == expected_counts
    assert comparison == ScoreComparison(
        part_comparisons=(expected_part_comparison,),
        measure_count_difference=0,
    )


def test_compare_scores_counts_a_wrong_pitch_as_substitution_with_equal_length() -> None:
    transcribed = _one_line_score(QUARTER_C4, QUARTER_E4)
    answer_key = _one_line_score(QUARTER_C4, QUARTER_D4)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.event_counts().edit_distance == 1
    assert comparison.event_counts().pitch_accuracy() == 0.5
    assert comparison.event_counts().length_accuracy() == 1.0


def test_compare_scores_counts_a_missing_event_as_deletion() -> None:
    transcribed = _one_line_score(QUARTER_C4, QUARTER_E4)
    answer_key = _one_line_score(QUARTER_C4, QUARTER_D4, QUARTER_E4)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.event_counts().edit_distance == 1
    assert comparison.event_counts().aligned_pair_count == 2
    assert comparison.event_counts().equal_pitch_count == 2


def test_compare_scores_counts_an_extra_event_as_insertion() -> None:
    transcribed = _one_line_score(QUARTER_C4, QUARTER_REST, QUARTER_D4)
    answer_key = _one_line_score(QUARTER_C4, QUARTER_D4)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.event_counts().edit_distance == 1
    assert comparison.event_counts().event_error_rate() == 0.5
    assert comparison.event_counts().aligned_pair_count == 2


def test_score_comparison_rates_are_none_without_anything_to_divide_by() -> None:
    empty_score = ComparedScore(measure_count=0, parts=())

    comparison = compare_scores(transcribed=empty_score, answer_key=empty_score)

    assert comparison.event_counts().event_error_rate() is None
    assert comparison.event_counts().pitch_accuracy() is None
    assert comparison.event_counts().length_accuracy() is None


def test_compare_scores_pairs_parts_by_place_and_counts_each_part() -> None:
    soprano = replace(_one_line_part(QUARTER_C4, QUARTER_D4), name="Soprano")
    alto = replace(_one_line_part(QUARTER_C4), name="Alto")
    transcribed = _score_of_parts(soprano, replace(alto, name="Alt"))
    answer_key = _score_of_parts(soprano, replace(_one_line_part(QUARTER_E4), name="Alto"))

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    soprano_comparison, alto_comparison = comparison.part_comparisons
    assert soprano_comparison.event_counts.event_error_rate() == 0
    assert alto_comparison.part_number == 2
    assert alto_comparison.transcribed_part_name == "Alt"
    assert alto_comparison.answer_key_part_name == "Alto"
    assert alto_comparison.event_counts.pitch_accuracy() == 0
    assert comparison.event_counts().edit_distance == 1
    assert comparison.event_counts().answer_key_event_count == 3


def test_compare_scores_counts_an_answer_key_part_without_partner_as_deletions() -> None:
    transcribed = _one_line_score(QUARTER_C4)
    tenor = replace(_one_line_part(QUARTER_D4, QUARTER_E4), name="Tenor")
    answer_key = _score_of_parts(_one_line_part(QUARTER_C4), tenor)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    missing_part = comparison.part_comparisons[1]
    assert missing_part.transcribed_part_name is None
    assert missing_part.answer_key_part_name == "Tenor"
    assert missing_part.event_counts.edit_distance == 2
    assert comparison.event_counts().event_error_rate() == 2 / 3


# Flag score


def test_compare_scores_counts_flags_against_wrong_events_per_check() -> None:
    note_head_flag = frozenset({FlagSource.NOTE_HEAD_CHECK})
    rule_flag = frozenset({FlagSource.RULE_CHECK})
    transcribed = _one_line_score(
        replace(QUARTER_C4, flagged_by=rule_flag),
        replace(QUARTER_E4, flagged_by=note_head_flag),
        QUARTER_E4,
    )
    answer_key = _one_line_score(QUARTER_C4, QUARTER_D4, QUARTER_D4)

    flag_score = compare_scores(transcribed=transcribed, answer_key=answer_key).flag_score()

    assert flag_score.all_checks == FlagCounts(
        read_event_count=3,
        wrong_event_count=2,
        flagged_event_count=2,
        flagged_wrong_event_count=1,
    )
    assert flag_score.note_head_check == FlagCounts(
        read_event_count=3,
        wrong_event_count=2,
        flagged_event_count=1,
        flagged_wrong_event_count=1,
    )

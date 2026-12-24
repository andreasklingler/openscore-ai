from dataclasses import replace
from fractions import Fraction

import pytest

from app.domain.comparison.flags import (
    FlagCounts,
    FlagSource,
)
from app.domain.comparison.score_comparison import (
    ComparedEvent,
    ComparedEventKind,
    ComparedPart,
    ComparedScore,
    ComparedVoiceInMeasure,
    ComparedVoiceLine,
    EventCounts,
    PartComparison,
    ScoreComparison,
    compare_scores,
    compared_score_from_score,
    sum_event_counts,
)
from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.signatures import (
    TimeSignature,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from tests.unit.domain.sample_elements import (
    MIDDLE_C,
    sample_measure,
    sample_note,
    sample_rest,
)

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
HALF_E4 = ComparedEvent(kind=ComparedEventKind.NOTE, pitch=E4, length=HALF_LENGTH)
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


def test_compared_event_rejects_a_note_without_pitch() -> None:
    with pytest.raises(InvalidDomainValueError, match="note must have a pitch"):
        ComparedEvent(kind=ComparedEventKind.NOTE, pitch=None, length=QUARTER_LENGTH)


def test_compared_event_rejects_a_rest_with_pitch() -> None:
    with pytest.raises(InvalidDomainValueError, match="rest must not have a pitch"):
        ComparedEvent(kind=ComparedEventKind.REST, pitch=C4, length=QUARTER_LENGTH)


def test_compared_event_rejects_a_length_of_zero() -> None:
    with pytest.raises(InvalidDomainValueError, match="length must be positive"):
        ComparedEvent(kind=ComparedEventKind.REST, pitch=None, length=Fraction(0))


def test_compared_voice_line_rejects_voice_number_zero() -> None:
    with pytest.raises(InvalidDomainValueError, match="voice_number"):
        ComparedVoiceLine(voice_number=0, measures=())


def test_compared_voice_line_rejects_measures_out_of_order() -> None:
    second_measure = ComparedVoiceInMeasure(measure_index=1, events=())
    first_measure = ComparedVoiceInMeasure(measure_index=0, events=())

    with pytest.raises(InvalidDomainValueError, match="measure indexes must be increasing"):
        ComparedVoiceLine(voice_number=1, measures=(second_measure, first_measure))


def test_compared_voice_in_measure_rejects_a_negative_measure_index() -> None:
    with pytest.raises(InvalidDomainValueError, match="measure_index"):
        ComparedVoiceInMeasure(measure_index=-1, events=())


def test_compared_voice_line_gives_the_events_of_chosen_measures() -> None:
    first_measure = ComparedVoiceInMeasure(measure_index=0, events=(QUARTER_C4,))
    third_measure = ComparedVoiceInMeasure(measure_index=2, events=(QUARTER_D4, QUARTER_E4))
    voice_line = ComparedVoiceLine(voice_number=1, measures=(first_measure, third_measure))

    assert voice_line.events() == (QUARTER_C4, QUARTER_D4, QUARTER_E4)
    assert voice_line.events_in_measures(frozenset({1, 2})) == (QUARTER_D4, QUARTER_E4)


def test_compared_part_rejects_a_voice_number_used_twice() -> None:
    voice_line = ComparedVoiceLine(voice_number=1, measures=())

    with pytest.raises(InvalidDomainValueError, match="voice numbers"):
        ComparedPart(name="Melody", voice_lines=(voice_line, voice_line))


def test_compared_part_gives_events_of_chosen_measures_voice_line_after_voice_line() -> None:
    first_voice = _voice_line(voice_number=1, events=(QUARTER_C4,))
    second_voice = _voice_line(voice_number=2, events=(QUARTER_D4,))
    part = ComparedPart(name="Melody", voice_lines=(second_voice, first_voice))

    assert part.events_in_measures(frozenset({0})) == (QUARTER_C4, QUARTER_D4)
    assert part.events_in_measures(frozenset({1})) == ()


def test_compared_score_rejects_a_negative_measure_count() -> None:
    with pytest.raises(InvalidDomainValueError, match="measure_count"):
        ComparedScore(measure_count=-1, parts=())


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


def test_compared_score_from_score_gives_a_full_measure_rest_the_measure_length() -> None:
    whole_rest = replace(
        sample_rest("P1-pg1-m1-v1-e1"),
        duration=Duration(note_value=NoteValue.WHOLE),
        is_full_measure=True,
    )
    measure = replace(
        sample_measure(element_id="P1-pg1-m1", index=0),
        printed_time_signature=TimeSignature(beats=3, beat_unit=4),
        voices=(Voice(voice_number=1, events=(whole_rest,)),),
    )

    compared_score = compared_score_from_score(_score_of_measures(measure))

    assert compared_score.parts[0].voice_lines[0].events()[0].length == Fraction(3, 4)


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


def test_compared_score_from_score_makes_one_line_per_voice_number() -> None:
    first_voice = Voice(voice_number=1, events=(sample_note("P1-pg1-m1-v1-e1"),))
    second_voice = Voice(voice_number=2, events=(sample_rest("P1-pg1-m1-v2-e1"),))
    measure = replace(
        sample_measure(element_id="P1-pg1-m1", index=0), voices=(first_voice, second_voice)
    )

    compared_score = compared_score_from_score(_score_of_measures(measure))

    voice_lines = compared_score.parts[0].voice_lines
    voice_numbers = [voice_line.voice_number for voice_line in voice_lines]
    assert voice_numbers == [1, 2]


def test_compared_score_from_score_keeps_every_part_with_its_name_in_score_order() -> None:
    soprano = Part(
        element_id=element_id_from_text("P1"),
        name="Soprano",
        measures=(sample_measure(element_id="P1-pg1-m1", index=0),),
    )
    alto = Part(
        element_id=element_id_from_text("P2"),
        name="Alto",
        measures=(sample_measure(element_id="P2-pg1-m1", index=0),),
    )

    compared_score = compared_score_from_score(Score(parts=(soprano, alto)))

    assert [part.name for part in compared_score.parts] == ["Soprano", "Alto"]
    assert compared_score.measure_count == 1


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


def test_compare_scores_does_not_count_a_note_aligned_with_a_rest_as_note_pair() -> None:
    transcribed = _one_line_score(QUARTER_C4, QUARTER_REST)
    answer_key = _one_line_score(QUARTER_C4, QUARTER_D4)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.event_counts().aligned_pair_count == 2
    assert comparison.event_counts().aligned_note_pair_count == 1


def test_compare_scores_prefers_substitution_when_walking_back_from_the_end() -> None:
    transcribed = _one_line_score(HALF_E4)
    answer_key = _one_line_score(QUARTER_C4, HALF_D4)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.event_counts().edit_distance == 2
    assert comparison.event_counts().equal_length_count == 1


def test_compare_scores_counts_a_transcribed_line_without_partner_as_insertions() -> None:
    extra_line = _voice_line(voice_number=2, events=(QUARTER_C4, QUARTER_D4))
    first_line = _voice_line(voice_number=1, events=(QUARTER_C4,))
    transcribed = _score_of_parts(ComparedPart(name="Melody", voice_lines=(first_line, extra_line)))
    answer_key = _one_line_score(QUARTER_C4)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.event_counts().edit_distance == 2
    assert comparison.event_counts().answer_key_event_count == 1


def test_compare_scores_counts_an_answer_key_line_without_partner_as_deletions() -> None:
    transcribed = _score_of_parts(ComparedPart(name="Melody", voice_lines=()))
    answer_key = _one_line_score(QUARTER_C4, QUARTER_D4)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.event_counts().edit_distance == 2
    assert comparison.event_counts().event_error_rate() == 1.0


def test_compare_scores_subtracts_answer_key_measures_from_transcribed_measures() -> None:
    transcribed = replace(_one_line_score(QUARTER_C4), measure_count=3)
    answer_key = replace(_one_line_score(QUARTER_C4), measure_count=5)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.measure_count_difference == -2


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


def test_compare_scores_counts_a_transcribed_part_without_partner_as_insertions() -> None:
    transcribed = _score_of_parts(_one_line_part(QUARTER_C4), _one_line_part(QUARTER_D4))
    answer_key = _one_line_score(QUARTER_C4)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    extra_part = comparison.part_comparisons[1]
    assert extra_part.answer_key_part_name is None
    assert extra_part.event_counts.edit_distance == 1
    assert extra_part.event_counts.event_error_rate() is None


def test_sum_event_counts_adds_every_count() -> None:
    counts = compare_scores(
        transcribed=_one_line_score(QUARTER_C4, QUARTER_E4),
        answer_key=_one_line_score(QUARTER_C4, QUARTER_D4),
    ).event_counts()

    total = sum_event_counts([counts, counts])

    assert total == EventCounts(
        edit_distance=2,
        answer_key_event_count=4,
        aligned_pair_count=4,
        equal_length_count=4,
        aligned_note_pair_count=4,
        equal_pitch_count=2,
    )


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


def test_compared_score_from_score_keeps_who_flags_an_event() -> None:
    score = Score(
        title=None,
        composer=None,
        parts=(
            Part(
                element_id=element_id_from_text("P1"),
                name="Melody",
                measures=(sample_measure(element_id="P1-m1", index=0),),
            ),
        ),
    )
    flagged = {element_id_from_text("P1-m1-v1-e1"): frozenset({FlagSource.RULE_CHECK})}

    compared_score = compared_score_from_score(score, flagged=flagged)

    (event,) = compared_score.parts[0].voice_lines[0].events()
    assert event.flagged_by == frozenset({FlagSource.RULE_CHECK})


def test_a_wrong_length_is_no_miss_of_the_note_head_check() -> None:
    transcribed = _one_line_score(QUARTER_D4)
    answer_key = _one_line_score(HALF_D4)

    flag_score = compare_scores(transcribed=transcribed, answer_key=answer_key).flag_score()

    assert flag_score.all_checks.wrong_event_count == 1
    assert flag_score.note_head_check.wrong_event_count == 0


def test_an_extra_event_counts_as_wrong_in_the_flag_score() -> None:
    transcribed = _one_line_score(QUARTER_C4, QUARTER_E4)
    answer_key = _one_line_score(QUARTER_C4)

    flag_score = compare_scores(transcribed=transcribed, answer_key=answer_key).flag_score()

    assert flag_score.all_checks.read_event_count == 2
    assert flag_score.all_checks.wrong_event_count == 1

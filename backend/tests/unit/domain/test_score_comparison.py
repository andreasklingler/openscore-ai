from dataclasses import replace
from fractions import Fraction

import pytest

from app.domain.score.duration import Duration, NoteValue
from app.domain.score.element_id import element_id_from_text
from app.domain.score.measure import Measure, Voice
from app.domain.score.pitch import Pitch, Step
from app.domain.score.score import Part, Score
from app.domain.score.signatures import TimeSignature
from app.domain.score_comparison import (
    ComparedEvent,
    ComparedEventKind,
    ComparedScore,
    ComparedVoiceLine,
    ScoreComparison,
    compare_scores,
    compared_score_from_score,
)
from app.domain.validation import InvalidDomainValueError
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


def _one_line_score(*events: ComparedEvent) -> ComparedScore:
    voice_line = ComparedVoiceLine(voice_number=1, events=events)
    return ComparedScore(measure_count=1, voice_lines=(voice_line,))


# ComparedEvent, ComparedVoiceLine, ComparedScore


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
        ComparedVoiceLine(voice_number=0, events=())


def test_compared_score_rejects_a_voice_number_used_twice() -> None:
    voice_line = ComparedVoiceLine(voice_number=1, events=())

    with pytest.raises(InvalidDomainValueError, match="voice numbers"):
        ComparedScore(measure_count=1, voice_lines=(voice_line, voice_line))


def test_compared_score_rejects_a_negative_measure_count() -> None:
    with pytest.raises(InvalidDomainValueError, match="measure_count"):
        ComparedScore(measure_count=-1, voice_lines=())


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
    expected_line = ComparedVoiceLine(voice_number=1, events=(expected_note, QUARTER_REST))
    assert compared_score == ComparedScore(measure_count=1, voice_lines=(expected_line,))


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

    assert compared_score.voice_lines[0].events[0].length == Fraction(3, 4)


def test_compared_score_from_score_joins_measures_and_keeps_tied_notes_separate() -> None:
    tied_note = replace(sample_note("P1-pg1-m1-v1-e1"), tied_to_next=True)
    first_measure = replace(
        sample_measure(element_id="P1-pg1-m1", index=0),
        voices=(Voice(voice_number=1, events=(tied_note,)),),
    )
    second_measure = sample_measure(element_id="P1-pg1-m2", index=1)

    compared_score = compared_score_from_score(_score_of_measures(first_measure, second_measure))

    middle_c = ComparedEvent(kind=ComparedEventKind.NOTE, pitch=MIDDLE_C, length=QUARTER_LENGTH)
    expected_line = ComparedVoiceLine(voice_number=1, events=(middle_c, middle_c))
    assert compared_score == ComparedScore(measure_count=2, voice_lines=(expected_line,))


def test_compared_score_from_score_makes_one_line_per_voice_number() -> None:
    first_voice = Voice(voice_number=1, events=(sample_note("P1-pg1-m1-v1-e1"),))
    second_voice = Voice(voice_number=2, events=(sample_rest("P1-pg1-m1-v2-e1"),))
    measure = replace(
        sample_measure(element_id="P1-pg1-m1", index=0), voices=(first_voice, second_voice)
    )

    compared_score = compared_score_from_score(_score_of_measures(measure))

    voice_numbers = [voice_line.voice_number for voice_line in compared_score.voice_lines]
    assert voice_numbers == [1, 2]


def test_compared_score_from_score_rejects_more_than_one_part() -> None:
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

    with pytest.raises(ValueError, match="one part"):
        compared_score_from_score(Score(parts=(soprano, alto)))


# compare_scores


def test_compare_scores_of_equal_scores_is_perfect() -> None:
    score = _one_line_score(QUARTER_C4, QUARTER_REST, HALF_D4)

    comparison = compare_scores(transcribed=score, answer_key=score)

    assert comparison == ScoreComparison(
        edit_distance=0,
        answer_key_event_count=3,
        aligned_pair_count=3,
        equal_length_count=3,
        aligned_note_pair_count=2,
        equal_pitch_count=2,
        measure_count_difference=0,
    )


def test_compare_scores_counts_a_wrong_pitch_as_substitution_with_equal_length() -> None:
    transcribed = _one_line_score(QUARTER_C4, QUARTER_E4)
    answer_key = _one_line_score(QUARTER_C4, QUARTER_D4)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.edit_distance == 1
    assert comparison.pitch_accuracy() == 0.5
    assert comparison.length_accuracy() == 1.0


def test_compare_scores_counts_a_missing_event_as_deletion() -> None:
    transcribed = _one_line_score(QUARTER_C4, QUARTER_E4)
    answer_key = _one_line_score(QUARTER_C4, QUARTER_D4, QUARTER_E4)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.edit_distance == 1
    assert comparison.aligned_pair_count == 2
    assert comparison.equal_pitch_count == 2


def test_compare_scores_counts_an_extra_event_as_insertion() -> None:
    transcribed = _one_line_score(QUARTER_C4, QUARTER_REST, QUARTER_D4)
    answer_key = _one_line_score(QUARTER_C4, QUARTER_D4)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.edit_distance == 1
    assert comparison.event_error_rate() == 0.5
    assert comparison.aligned_pair_count == 2


def test_compare_scores_does_not_count_a_note_aligned_with_a_rest_as_note_pair() -> None:
    transcribed = _one_line_score(QUARTER_C4, QUARTER_REST)
    answer_key = _one_line_score(QUARTER_C4, QUARTER_D4)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.aligned_pair_count == 2
    assert comparison.aligned_note_pair_count == 1


def test_compare_scores_prefers_substitution_when_walking_back_from_the_end() -> None:
    transcribed = _one_line_score(HALF_E4)
    answer_key = _one_line_score(QUARTER_C4, HALF_D4)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.edit_distance == 2
    assert comparison.equal_length_count == 1


def test_compare_scores_counts_a_transcribed_line_without_partner_as_insertions() -> None:
    extra_line = ComparedVoiceLine(voice_number=2, events=(QUARTER_C4, QUARTER_D4))
    transcribed = replace(
        _one_line_score(QUARTER_C4),
        voice_lines=(*_one_line_score(QUARTER_C4).voice_lines, extra_line),
    )
    answer_key = _one_line_score(QUARTER_C4)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.edit_distance == 2
    assert comparison.answer_key_event_count == 1


def test_compare_scores_counts_an_answer_key_line_without_partner_as_deletions() -> None:
    transcribed = ComparedScore(measure_count=1, voice_lines=())
    answer_key = _one_line_score(QUARTER_C4, QUARTER_D4)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.edit_distance == 2
    assert comparison.event_error_rate() == 1.0


def test_compare_scores_subtracts_answer_key_measures_from_transcribed_measures() -> None:
    transcribed = replace(_one_line_score(QUARTER_C4), measure_count=3)
    answer_key = replace(_one_line_score(QUARTER_C4), measure_count=5)

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.measure_count_difference == -2


def test_score_comparison_rates_are_none_without_anything_to_divide_by() -> None:
    empty_score = ComparedScore(measure_count=0, voice_lines=())

    comparison = compare_scores(transcribed=empty_score, answer_key=empty_score)

    assert comparison.event_error_rate() is None
    assert comparison.pitch_accuracy() is None
    assert comparison.length_accuracy() is None

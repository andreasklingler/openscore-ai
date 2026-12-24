from fractions import Fraction

import pytest

from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.score_position import (
    ScorePosition,
)
from app.domain.score.basics.signatures import (
    TimeSignature,
)
from app.domain.score.model.events import (
    Event,
    Note,
    Rest,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.score.model.score import (
    Part,
)
from app.domain.score.views.timed_events import (
    TimedEvent,
    TimedVoiceInMeasure,
    TimedVoiceLine,
    timed_events,
)
from tests.unit.domain.sample_elements import (
    MIDDLE_C,
    sample_note,
    sample_provenance,
    sample_rest,
)

THREE_FOUR = TimeSignature(beats=3, beat_unit=4)
SIX_EIGHT = TimeSignature(beats=6, beat_unit=8)
WHOLE = Duration(note_value=NoteValue.WHOLE)
DOTTED_HALF = Duration(note_value=NoteValue.HALF, dots=1)
EIGHTH = Duration(note_value=NoteValue.EIGHTH)


def _measure_with_voices(
    *, index: int, voices: tuple[Voice, ...], time_signature: TimeSignature | None = None
) -> Measure:
    return Measure(
        element_id=element_id_from_text(f"P1-pg1-m{index + 1}"),
        index=index,
        printed_time_signature=time_signature,
        voices=voices,
        provenance=sample_provenance(),
    )


def _voice(*, voice_number: int, events: tuple[Event, ...]) -> Voice:
    return Voice(voice_number=voice_number, events=events)


def _part_of(*measures: Measure) -> Part:
    return Part(element_id=element_id_from_text("P1"), name="Melody", measures=measures)


def _note_with_duration(*, element_id: str, duration: Duration) -> Note:
    return Note(
        element_id=element_id_from_text(element_id),
        pitch=MIDDLE_C,
        duration=duration,
        provenance=sample_provenance(),
    )


def _full_measure_rest(element_id: str) -> Rest:
    return Rest(
        element_id=element_id_from_text(element_id),
        duration=WHOLE,
        is_full_measure=True,
        provenance=sample_provenance(),
    )


def _single_measure_part(*events: Event) -> Part:
    voice = _voice(voice_number=1, events=events)
    return _part_of(_measure_with_voices(index=0, voices=(voice,)))


def _two_measure_part(
    *, first_measure_voices: tuple[Voice, ...], second_measure_voices: tuple[Voice, ...]
) -> Part:
    first_measure = _measure_with_voices(index=0, voices=first_measure_voices)
    second_measure = _measure_with_voices(index=1, voices=second_measure_voices)
    return _part_of(first_measure, second_measure)


def _events_of_first_measure(part: Part) -> tuple[TimedEvent, ...]:
    return timed_events(part)[0].measures[0].events


def test_events_of_a_voice_follow_each_other_from_the_measure_start() -> None:
    part = _single_measure_part(sample_note("n1"), sample_rest("r1"), sample_note("n2"))

    events = _events_of_first_measure(part)

    offsets = [timed_event.position.offset for timed_event in events]
    assert offsets == [Fraction(0), Fraction(1, 4), Fraction(1, 2)]


def test_each_measure_starts_again_at_offset_zero() -> None:
    part = _two_measure_part(
        first_measure_voices=(
            _voice(voice_number=1, events=(sample_note("n1"), sample_note("n2"))),
        ),
        second_measure_voices=(_voice(voice_number=1, events=(sample_note("n3"),)),),
    )

    second_measure = timed_events(part)[0].measures[1]

    expected_position = ScorePosition(measure_index=1, offset=Fraction(0))
    assert second_measure.events[0].position == expected_position


def test_voice_in_measure_keeps_its_staff_and_measure_index() -> None:
    voice = Voice(voice_number=1, staff_number=2, events=(sample_note("n1"),))
    part = _part_of(_measure_with_voices(index=0, voices=(voice,)))

    voice_in_measure = timed_events(part)[0].measures[0]

    assert (voice_in_measure.measure_index, voice_in_measure.staff_number) == (0, 2)


def test_voice_lines_are_ordered_by_voice_number() -> None:
    second_voice = _voice(voice_number=2, events=(sample_note("n2"),))
    first_voice = _voice(voice_number=1, events=(sample_note("n1"),))
    part = _part_of(_measure_with_voices(index=0, voices=(second_voice, first_voice)))

    voice_lines = timed_events(part)

    assert [voice_line.voice_number for voice_line in voice_lines] == [1, 2]


def test_voice_line_has_no_entry_for_a_measure_without_that_voice() -> None:
    part = _two_measure_part(
        first_measure_voices=(
            _voice(voice_number=1, events=(sample_note("n1"),)),
            _voice(voice_number=2, events=(sample_note("n2"),)),
        ),
        second_measure_voices=(_voice(voice_number=1, events=(sample_note("n3"),)),),
    )

    second_voice_line = timed_events(part)[1]

    measure_indexes = [entry.measure_index for entry in second_voice_line.measures]
    assert measure_indexes == [0]


def test_empty_voice_keeps_an_entry_without_events() -> None:
    part = _single_measure_part()

    voice_in_measure = timed_events(part)[0].measures[0]

    assert voice_in_measure.events == ()


def test_note_length_is_its_written_length() -> None:
    part = _single_measure_part(_note_with_duration(element_id="n1", duration=DOTTED_HALF))

    events = _events_of_first_measure(part)

    assert events[0].length == Fraction(3, 4)


def test_rest_that_is_not_full_measure_keeps_its_written_length() -> None:
    voice = _voice(voice_number=1, events=(sample_rest("r1"),))
    measure = _measure_with_voices(index=0, voices=(voice,), time_signature=THREE_FOUR)

    events = _events_of_first_measure(_part_of(measure))

    assert events[0].length == Fraction(1, 4)


def test_full_measure_rest_lasts_the_measure_length_in_force() -> None:
    voice = _voice(voice_number=1, events=(_full_measure_rest("r1"),))
    measure = _measure_with_voices(index=0, voices=(voice,), time_signature=THREE_FOUR)

    events = _events_of_first_measure(_part_of(measure))

    assert events[0].length == Fraction(3, 4)


def test_full_measure_rest_without_time_signature_falls_back_to_written_length() -> None:
    part = _single_measure_part(_full_measure_rest("r1"))

    events = _events_of_first_measure(part)

    assert events[0].length == Fraction(1, 1)


def test_full_measure_rest_uses_a_time_signature_printed_earlier() -> None:
    first_measure = _measure_with_voices(
        index=0,
        voices=(_voice(voice_number=1, events=(sample_note("n1"),)),),
        time_signature=SIX_EIGHT,
    )
    second_measure = _measure_with_voices(
        index=1, voices=(_voice(voice_number=1, events=(_full_measure_rest("r1"),)),)
    )

    voice_line = timed_events(_part_of(first_measure, second_measure))[0]

    assert voice_line.measures[1].events[0].length == Fraction(3, 4)


def test_event_after_a_full_measure_rest_starts_at_the_measure_length() -> None:
    voice = _voice(voice_number=1, events=(_full_measure_rest("r1"), sample_note("n1")))
    measure = _measure_with_voices(index=0, voices=(voice,), time_signature=THREE_FOUR)

    events = _events_of_first_measure(_part_of(measure))

    assert events[1].position.offset == Fraction(3, 4)


def test_same_moment_in_different_rhythms_gets_equal_positions() -> None:
    quarters_part = _single_measure_part(sample_note("q1"), sample_note("q2"))
    eighths_part = _single_measure_part(
        _note_with_duration(element_id="e1", duration=EIGHTH),
        _note_with_duration(element_id="e2", duration=EIGHTH),
        sample_note("q3"),
    )

    second_quarter = _events_of_first_measure(quarters_part)[1]
    quarter_after_eighths = _events_of_first_measure(eighths_part)[2]

    assert second_quarter.position == quarter_after_eighths.position


def test_next_event_after_is_the_next_event_in_the_same_measure() -> None:
    voice_line = timed_events(_single_measure_part(sample_note("n1"), sample_note("n2")))[0]
    first_event, second_event = voice_line.measures[0].events

    assert voice_line.next_event_after(first_event) == second_event


def test_next_event_after_crosses_the_bar_line() -> None:
    part = _two_measure_part(
        first_measure_voices=(_voice(voice_number=1, events=(sample_note("n1"),)),),
        second_measure_voices=(_voice(voice_number=1, events=(sample_note("n2"),)),),
    )
    voice_line = timed_events(part)[0]
    last_of_first_measure = voice_line.measures[0].events[0]

    next_event = voice_line.next_event_after(last_of_first_measure)

    assert next_event == voice_line.measures[1].events[0]


def test_next_event_after_the_last_event_of_the_line_is_none() -> None:
    voice_line = timed_events(_single_measure_part(sample_note("n1")))[0]

    assert voice_line.next_event_after(voice_line.measures[0].events[0]) is None


def test_next_event_after_is_none_when_the_next_measure_lacks_the_voice() -> None:
    first_measure = _measure_with_voices(
        index=0, voices=(_voice(voice_number=2, events=(sample_note("n1"),)),)
    )
    second_measure = _measure_with_voices(
        index=1, voices=(_voice(voice_number=1, events=(sample_note("n2"),)),)
    )
    third_measure = _measure_with_voices(
        index=2, voices=(_voice(voice_number=2, events=(sample_note("n3"),)),)
    )
    part = _part_of(first_measure, second_measure, third_measure)
    second_voice_line = timed_events(part)[1]

    next_event = second_voice_line.next_event_after(second_voice_line.measures[0].events[0])

    assert next_event is None


def test_next_event_after_is_none_when_the_next_voice_is_empty() -> None:
    part = _two_measure_part(
        first_measure_voices=(_voice(voice_number=1, events=(sample_note("n1"),)),),
        second_measure_voices=(_voice(voice_number=1, events=()),),
    )
    voice_line = timed_events(part)[0]

    assert voice_line.next_event_after(voice_line.measures[0].events[0]) is None


def test_next_event_after_rejects_an_event_from_another_line() -> None:
    voice_line = TimedVoiceLine(
        voice_number=1,
        measures=(TimedVoiceInMeasure(measure_index=0, staff_number=1, events=()),),
    )
    foreign_event = _events_of_first_measure(_single_measure_part(sample_note("n9")))[0]

    with pytest.raises(ValueError, match="not in voice line"):
        voice_line.next_event_after(foreign_event)

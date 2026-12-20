from fractions import Fraction

from app.domain.score.duration import Duration, NoteValue
from app.domain.score.element_id import ElementId
from app.domain.score.events import Event, Note, Rest
from app.domain.score.measure import Measure, Voice
from app.domain.score.score import Part
from app.domain.score.signatures import TimeSignature
from app.domain.score.views.score_position import ScorePosition
from app.domain.score.views.timed_events import measure_length, timed_events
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
        element_id=ElementId(f"P1-pg1-m{index + 1}"),
        index=index,
        printed_time_signature=time_signature,
        voices=voices,
        provenance=sample_provenance(),
    )


def _voice(*, voice_number: int, events: tuple[Event, ...], staff_number: int = 1) -> Voice:
    return Voice(voice_number=voice_number, staff_number=staff_number, events=events)


def _part_of(*measures: Measure) -> Part:
    return Part(element_id=ElementId("P1"), name="Melody", measures=measures)


def _note_with_duration(*, element_id: str, duration: Duration) -> Note:
    return Note(
        element_id=ElementId(element_id),
        pitch=MIDDLE_C,
        duration=duration,
        provenance=sample_provenance(),
    )


def _full_measure_rest(element_id: str) -> Rest:
    return Rest(
        element_id=ElementId(element_id),
        duration=WHOLE,
        is_full_measure=True,
        provenance=sample_provenance(),
    )


def test_measure_length_of_three_four_is_three_quarters() -> None:
    assert measure_length(THREE_FOUR) == Fraction(3, 4)


def test_measure_length_of_six_eight_is_three_quarters() -> None:
    assert measure_length(SIX_EIGHT) == Fraction(3, 4)


def test_events_of_a_voice_follow_each_other_from_the_measure_start() -> None:
    voice = _voice(voice_number=1, events=(sample_note("n1"), sample_rest("r1"), sample_note("n2")))
    part = _part_of(_measure_with_voices(index=0, voices=(voice,)))

    voice_lines = timed_events(part)

    offsets = [timed_event.position.offset for timed_event in voice_lines[0].events]
    assert offsets == [Fraction(0), Fraction(1, 4), Fraction(1, 2)]


def test_each_event_keeps_its_note_or_rest_and_staff() -> None:
    note = sample_note("n1")
    voice = _voice(voice_number=1, events=(note,), staff_number=2)
    part = _part_of(_measure_with_voices(index=0, voices=(voice,)))

    timed_event = timed_events(part)[0].events[0]

    assert (timed_event.event, timed_event.staff_number) == (note, 2)


def test_each_measure_starts_again_at_offset_zero() -> None:
    first_voice = _voice(voice_number=1, events=(sample_note("n1"), sample_note("n2")))
    second_voice = _voice(voice_number=1, events=(sample_note("n3"),))
    first_measure = _measure_with_voices(index=0, voices=(first_voice,))
    second_measure = _measure_with_voices(index=1, voices=(second_voice,))

    voice_lines = timed_events(_part_of(first_measure, second_measure))

    last_position = voice_lines[0].events[-1].position
    assert last_position == ScorePosition(measure_index=1, offset=Fraction(0))


def test_voice_line_joins_voices_with_the_same_number_across_measures() -> None:
    first_measure = _measure_with_voices(
        index=0, voices=(_voice(voice_number=1, events=(sample_note("n1"),)),)
    )
    second_measure = _measure_with_voices(
        index=1, voices=(_voice(voice_number=1, events=(sample_note("n2"),)),)
    )

    voice_lines = timed_events(_part_of(first_measure, second_measure))

    element_ids = [timed_event.event.element_id for timed_event in voice_lines[0].events]
    assert element_ids == ["n1", "n2"]


def test_voice_lines_are_ordered_by_voice_number() -> None:
    second_voice = _voice(voice_number=2, events=(sample_note("n2"),))
    first_voice = _voice(voice_number=1, events=(sample_note("n1"),))
    part = _part_of(_measure_with_voices(index=0, voices=(second_voice, first_voice)))

    voice_lines = timed_events(part)

    assert [voice_line.voice_number for voice_line in voice_lines] == [1, 2]


def test_voice_line_skips_measures_without_that_voice() -> None:
    first_measure = _measure_with_voices(
        index=0,
        voices=(
            _voice(voice_number=1, events=(sample_note("n1"),)),
            _voice(voice_number=2, events=(sample_note("n2"),)),
        ),
    )
    second_measure = _measure_with_voices(
        index=1, voices=(_voice(voice_number=1, events=(sample_note("n3"),)),)
    )

    voice_lines = timed_events(_part_of(first_measure, second_measure))

    element_ids = [timed_event.event.element_id for timed_event in voice_lines[1].events]
    assert element_ids == ["n2"]


def test_empty_voice_adds_no_events() -> None:
    voice = _voice(voice_number=1, events=())
    part = _part_of(_measure_with_voices(index=0, voices=(voice,)))

    voice_lines = timed_events(part)

    assert voice_lines[0].events == ()


def test_note_length_is_its_written_length() -> None:
    voice = _voice(
        voice_number=1, events=(_note_with_duration(element_id="n1", duration=DOTTED_HALF),)
    )
    part = _part_of(_measure_with_voices(index=0, voices=(voice,)))

    timed_event = timed_events(part)[0].events[0]

    assert timed_event.length == Fraction(3, 4)


def test_full_measure_rest_lasts_the_measure_length_in_force() -> None:
    voice = _voice(voice_number=1, events=(_full_measure_rest("r1"),))
    measure = _measure_with_voices(index=0, voices=(voice,), time_signature=THREE_FOUR)

    timed_event = timed_events(_part_of(measure))[0].events[0]

    assert timed_event.length == Fraction(3, 4)


def test_full_measure_rest_without_time_signature_falls_back_to_written_length() -> None:
    voice = _voice(voice_number=1, events=(_full_measure_rest("r1"),))
    measure = _measure_with_voices(index=0, voices=(voice,))

    timed_event = timed_events(_part_of(measure))[0].events[0]

    assert timed_event.length == Fraction(1, 1)


def test_full_measure_rest_uses_a_time_signature_printed_earlier() -> None:
    first_voice = _voice(voice_number=1, events=(sample_note("n1"),))
    second_voice = _voice(voice_number=1, events=(_full_measure_rest("r1"),))
    first_measure = _measure_with_voices(index=0, voices=(first_voice,), time_signature=SIX_EIGHT)
    second_measure = _measure_with_voices(index=1, voices=(second_voice,))

    voice_lines = timed_events(_part_of(first_measure, second_measure))

    assert voice_lines[0].events[-1].length == Fraction(3, 4)


def test_same_moment_in_different_rhythms_gets_equal_positions() -> None:
    two_quarters = (sample_note("q1"), sample_note("q2"))
    two_eighths_then_quarter = (
        _note_with_duration(element_id="e1", duration=EIGHTH),
        _note_with_duration(element_id="e2", duration=EIGHTH),
        sample_note("q3"),
    )
    quarters_measure = _measure_with_voices(
        index=0, voices=(_voice(voice_number=1, events=two_quarters),)
    )
    eighths_measure = _measure_with_voices(
        index=0, voices=(_voice(voice_number=1, events=two_eighths_then_quarter),)
    )

    second_quarter = timed_events(_part_of(quarters_measure))[0].events[1]
    quarter_after_eighths = timed_events(_part_of(eighths_measure))[0].events[2]

    assert second_quarter.position == quarter_after_eighths.position

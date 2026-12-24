from fractions import Fraction

from app.domain.score.basics.duration import Duration, NoteValue
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.signatures import TimeSignature
from app.domain.score.model.events import Event, Rest
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part
from app.domain.score.views.timed_events import (
    TimedEvent,
    timed_events,
)
from tests.unit.domain.sample_elements import sample_note, sample_provenance, sample_rest

THREE_FOUR = TimeSignature(beats=3, beat_unit=4)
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


def test_voice_lines_are_ordered_by_voice_number() -> None:
    second_voice = _voice(voice_number=2, events=(sample_note("n2"),))
    first_voice = _voice(voice_number=1, events=(sample_note("n1"),))
    part = _part_of(_measure_with_voices(index=0, voices=(second_voice, first_voice)))

    voice_lines = timed_events(part)

    assert [voice_line.voice_number for voice_line in voice_lines] == [1, 2]


def test_full_measure_rest_lasts_the_measure_length_in_force() -> None:
    voice = _voice(voice_number=1, events=(_full_measure_rest("r1"),))
    measure = _measure_with_voices(index=0, voices=(voice,), time_signature=THREE_FOUR)

    events = _events_of_first_measure(_part_of(measure))

    assert events[0].length == Fraction(3, 4)


def test_next_event_after_crosses_the_bar_line() -> None:
    part = _two_measure_part(
        first_measure_voices=(_voice(voice_number=1, events=(sample_note("n1"),)),),
        second_measure_voices=(_voice(voice_number=1, events=(sample_note("n2"),)),),
    )
    voice_line = timed_events(part)[0]
    last_of_first_measure = voice_line.measures[0].events[0]

    next_event = voice_line.next_event_after(last_of_first_measure)

    assert next_event == voice_line.measures[1].events[0]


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

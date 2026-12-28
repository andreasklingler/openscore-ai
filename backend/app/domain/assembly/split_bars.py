"""Join a bar that is written over two lines of a part into one measure.

A handwritten part may end a line in the middle of a bar and go on with it on the next line.
The page reading returns the two halves as two measures. Both are then too short, would be
filled up with rests, and every later bar of the part would be one off. Pure domain code.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from fractions import Fraction
from itertools import pairwise

from app.domain.score.marks.directions import Direction
from app.domain.score.marks.repeats import combined_repeat_marks
from app.domain.score.model.events import Chord, Event, Rest
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part, Score
from app.domain.score.views.effective_signatures import EffectiveSignatures, effective_signatures


@dataclass(frozen=True, slots=True, kw_only=True)
class _Halves:
    """Two neighbouring measures that may be one bar.

    Attributes:
        first: The last measure of a line.
        second: The first measure of the next line.
        signatures: The signs in force at the first measure.
    """

    first: Measure
    second: Measure
    signatures: EffectiveSignatures


def join_split_bars(score: Score) -> Score:
    """Join the bars of a one-part score that go on over a line break.

    Two measures are joined when they stand on different lines, no sign separates them, every
    voice of both is shorter than a bar and the two halves of each voice add up to exactly one.
    A score with several parts is left as it is: its lines end at a bar line.

    Args:
        score: The score as assembled, before any bar is corrected.

    Returns:
        The score with the joined measures, numbered anew.
    """
    if len(score.parts) != 1:
        return score
    (part,) = score.parts
    return replace(score, parts=(_part_with_joined_bars(part),))


def _part_with_joined_bars(part: Part) -> Part:
    second_halves = _indexes_of_second_halves(part)
    measures: list[Measure] = []
    for index, measure in enumerate(part.measures):
        if index in second_halves:
            measures[-1] = _joined_measure(first=measures[-1], second=measure)
        else:
            measures.append(measure)
    renumbered = tuple(replace(measure, index=index) for index, measure in enumerate(measures))
    return replace(part, measures=renumbered)


def _indexes_of_second_halves(part: Part) -> set[int]:
    """The measures to join to the one before; a bar has two halves at most."""
    signatures_per_measure = effective_signatures(part)
    second_halves: set[int] = set()
    for index, (first, second) in enumerate(pairwise(part.measures)):
        halves = _Halves(first=first, second=second, signatures=signatures_per_measure[index])
        is_first_free = index not in second_halves
        if is_first_free and _is_one_bar(halves):
            second_halves.add(index + 1)
    return second_halves


def _is_one_bar(halves: _Halves) -> bool:
    """A line break inside a bar: no sign ends the bar, and each voice adds up to one bar."""
    time_signature = halves.signatures.time_signature
    if time_signature is None:
        return False
    bar_length = time_signature.measure_length()
    return _is_line_break_without_signs(halves) and _voices_add_up_to(
        halves=halves, bar_length=bar_length
    )


def _voices_add_up_to(*, halves: _Halves, bar_length: Fraction) -> bool:
    """The same voices in both halves, each making one bar, and no rest that fills a measure."""
    voices = (*halves.first.voices, *halves.second.voices)
    has_full_measure_rest = any(_has_full_measure_rest(voice.events) for voice in voices)
    first_lengths = _voice_lengths(halves.first)
    second_lengths = _voice_lengths(halves.second)
    has_same_voices = bool(first_lengths) and first_lengths.keys() == second_lengths.keys()
    if has_full_measure_rest or not has_same_voices:
        return False
    return all(
        _are_two_parts_of_a_bar(
            first_length=first_length,
            second_length=second_lengths[number],
            bar_length=bar_length,
        )
        for number, first_length in first_lengths.items()
    )


def _are_two_parts_of_a_bar(
    *, first_length: Fraction, second_length: Fraction, bar_length: Fraction
) -> bool:
    are_both_sung = first_length > 0 and second_length > 0
    return are_both_sung and first_length + second_length == bar_length


def _is_line_break_without_signs(halves: _Halves) -> bool:
    """Whether a new line starts between the measures and nothing there ends the bar.

    A key or clef repeated at the start of the new line is allowed; a changed one is not.
    """
    first, second = halves.first, halves.second
    first_line = (first.provenance.page_number, first.provenance.system_number)
    second_line = (second.provenance.page_number, second.provenance.system_number)
    repeats_key = second.printed_key_signature in (None, halves.signatures.key_signature)
    repeats_clefs = all(
        clef.clef == halves.signatures.clef_on_staff(clef.staff_number)
        for clef in second.printed_clefs
    )
    has_bar_sign = (
        first.closing_bar_line is not None
        or first.repeat_marks.ends_repeat
        or second.repeat_marks.starts_repeat
        or second.printed_time_signature is not None
    )
    return first_line != second_line and repeats_key and repeats_clefs and not has_bar_sign


def _voice_lengths(measure: Measure) -> dict[int, Fraction]:
    """The length of each voice with events."""
    return {voice.voice_number: _length(voice.events) for voice in measure.voices if voice.events}


def _has_full_measure_rest(events: Iterable[Event]) -> bool:
    return any(isinstance(event, Rest) and event.is_full_measure for event in events)


def _length(events: tuple[Event, ...]) -> Fraction:
    lengths = (
        event.notes[0].duration.length() if isinstance(event, Chord) else event.duration.length()
        for event in events
    )
    return sum(lengths, Fraction(0))


def _joined_measure(*, first: Measure, second: Measure) -> Measure:
    second_events = {voice.voice_number: voice.events for voice in second.voices}
    first_lengths = _voice_lengths(first)
    offset = max(first_lengths.values())
    voices: list[Voice] = [
        replace(voice, events=(*voice.events, *second_events.get(voice.voice_number, ())))
        for voice in first.voices
    ]
    return replace(
        first,
        voices=tuple(voices),
        directions=(
            *first.directions,
            *(_later_by(direction=direction, offset=offset) for direction in second.directions),
        ),
        repeat_marks=combined_repeat_marks((first.repeat_marks, second.repeat_marks)),
        closing_bar_line=second.closing_bar_line,
        jump_marks=second.jump_marks,
    )


def _later_by(*, direction: Direction, offset: Fraction) -> Direction:
    place = replace(direction.place, offset=direction.place.offset + offset)
    return replace(direction, place=place)

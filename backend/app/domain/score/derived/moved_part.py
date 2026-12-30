"""A part with every note and key signature moved by one interval.

Where a key would need more than six sharps or flats, the move is spelled with the neighbouring
letter name, for the key and its notes alike: E major down a semitone is E flat, not D sharp.
"""

from dataclasses import replace

from app.domain.score.basics.signatures import KeySignature
from app.domain.score.instruments.transposition import Interval, moved_pitch
from app.domain.score.model.events import Chord, Event, Note, Rest
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part, part_with_measures
from app.domain.score.views.effective_signatures import effective_signatures

NO_SHARPS_OR_FLATS = KeySignature(fifths=0)

_MOST_SIGNS = 6
"""Six sharps or flats reach every key; a key with seven has a simpler name."""

_FIFTHS_PER_LETTER = 12
_FIFTHS_PER_SEMITONE = 7


def part_moved_by(*, part: Part, interval: Interval) -> Part:
    """Every note and every key signature of the part moves by the interval.

    Args:
        part: The part as stored.
        interval: How far to move.

    Returns:
        The moved part, with the same element ids.
    """
    moved_measures: list[Measure] = []
    for measure, signatures in zip(part.measures, effective_signatures(part), strict=True):
        # A sheet without a key signature is in C.
        key = signatures.key_signature or NO_SHARPS_OR_FLATS
        readable = _readable_interval(key=key, interval=interval)
        is_first_measure = not moved_measures
        # C needs a signature of its own once it is moved.
        if is_first_measure:
            measure = replace(measure, printed_key_signature=key)
        moved_measures.append(_moved_measure(measure=measure, interval=readable))
    return part_with_measures(part=part, measures=tuple(moved_measures))


def _readable_interval(*, key: KeySignature, interval: Interval) -> Interval:
    """The same number of semitones, spelled so that the moved key has at most six signs."""
    letters = interval.diatonic_steps
    while _fifths_after(key=key, semitones=interval.semitones, letters=letters) > _MOST_SIGNS:
        letters += 1
    while _fifths_after(key=key, semitones=interval.semitones, letters=letters) < -_MOST_SIGNS:
        letters -= 1
    return Interval(diatonic_steps=letters, semitones=interval.semitones)


def _fifths_after(*, key: KeySignature, semitones: int, letters: int) -> int:
    """Sharps (positive) or flats of the key after a move."""
    return key.fifths + _FIFTHS_PER_SEMITONE * semitones - _FIFTHS_PER_LETTER * letters


def _moved_measure(*, measure: Measure, interval: Interval) -> Measure:
    key = measure.printed_key_signature
    if key is not None:
        fifths = _fifths_after(
            key=key, semitones=interval.semitones, letters=interval.diatonic_steps
        )
        key = KeySignature(fifths=fifths)
    voices = tuple(_moved_voice(voice=voice, interval=interval) for voice in measure.voices)
    return replace(measure, printed_key_signature=key, voices=voices)


def _moved_voice(*, voice: Voice, interval: Interval) -> Voice:
    """What was read before a correction is not printed, so only the events move."""
    events = tuple(_moved_event(event=event, interval=interval) for event in voice.events)
    return replace(voice, events=events, events_as_read=None)


def _moved_event(*, event: Event, interval: Interval) -> Event:
    match event:
        case Note():
            return replace(event, pitch=moved_pitch(event.pitch, interval=interval))
        case Chord():
            notes = tuple(
                replace(note, pitch=moved_pitch(note.pitch, interval=interval))
                for note in event.notes
            )
            return Chord(notes=notes)
        case Rest():
            return event

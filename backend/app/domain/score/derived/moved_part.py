"""A part with every note and key signature moved by one interval."""

from dataclasses import replace

from app.domain.score.basics.signatures import KeySignature
from app.domain.score.instruments.transposition import Interval, moved_pitch
from app.domain.score.model.events import Chord, Event, Note, Rest
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part, part_with_measures

NO_SHARPS_OR_FLATS = KeySignature(fifths=0)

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
    first_measure = part.measures[0]
    # A sheet without a key signature is in C, which needs one once it is moved.
    if first_measure.printed_key_signature is None:
        first_measure = replace(first_measure, printed_key_signature=NO_SHARPS_OR_FLATS)
    measures = (first_measure, *part.measures[1:])
    moved_measures = tuple(
        _moved_measure(measure=measure, interval=interval) for measure in measures
    )
    return part_with_measures(part=part, measures=moved_measures)


def key_moved_by(*, key: KeySignature, interval: Interval) -> KeySignature:
    """The key signature after a move, rewritten if it would need more than seven signs."""
    fifths = (
        key.fifths
        + _FIFTHS_PER_SEMITONE * interval.semitones
        - _FIFTHS_PER_LETTER * interval.diatonic_steps
    )
    # Seven flats or sharps is the most; past that, the same key has a name 12 signs away.
    if fifths > 7:
        fifths -= _FIFTHS_PER_LETTER
    if fifths < -7:
        fifths += _FIFTHS_PER_LETTER
    return KeySignature(fifths=fifths)


def _moved_measure(*, measure: Measure, interval: Interval) -> Measure:
    key = measure.printed_key_signature
    if key is not None:
        key = key_moved_by(key=key, interval=interval)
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

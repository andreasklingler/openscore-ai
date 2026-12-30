"""A part with every note and key signature moved by one interval.

Where a key would need more than six sharps or flats, the move is spelled with the neighbouring
letter name, for the key and its notes alike: E major down a semitone is E flat, not D sharp.
A note tied over a bar line keeps its spelling, so that the tie is not lost at a key change.
"""

from collections.abc import Mapping
from dataclasses import replace

from app.domain.score.basics.pitch import Pitch
from app.domain.score.basics.score_position import FIRST_MEASURE_INDEX
from app.domain.score.basics.signatures import KeySignature
from app.domain.score.instruments.transposition import Interval, moved_pitch
from app.domain.score.model.events import Chord, Event, Note, Rest, notes_of_event
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part, part_with_measures
from app.domain.score.views.effective_signatures import effective_signatures

NO_SHARPS_OR_FLATS = KeySignature(fifths=0)

type Spellings = Mapping[Pitch, Pitch]
"""New pitches by the pitches they were before the move."""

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
        # C needs a signature of its own once it is moved.
        if measure.index == FIRST_MEASURE_INDEX:
            measure = replace(measure, printed_key_signature=key)
            tied_spellings: Mapping[int, Spellings] = {}
        else:
            tied_spellings = _spellings_tied_over(
                before=part.measures[measure.index - 1], moved=moved_measures[-1]
            )
        moved_measure = _moved_measure(
            measure=measure, interval=readable, tied_spellings=tied_spellings
        )
        moved_measures.append(moved_measure)
    return part_with_measures(part=part, measures=tuple(moved_measures))


def _spellings_tied_over(*, before: Measure, moved: Measure) -> Mapping[int, Spellings]:
    """How the notes a bar ties into the next one are now spelled, per voice line."""
    spellings: dict[int, Spellings] = {}
    for voice, moved_voice in zip(before.voices, moved.voices, strict=True):
        if voice.events:
            spellings[voice.voice_number] = _tied_spellings_of_event(
                event=voice.events[-1], moved_event=moved_voice.events[-1]
            )
    return spellings


def _tied_spellings_of_event(*, event: Event, moved_event: Event) -> Spellings:
    notes = zip(notes_of_event(event), notes_of_event(moved_event), strict=True)
    return {note.pitch: moved_note.pitch for note, moved_note in notes if note.tied_to_next}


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


def _moved_measure(
    *, measure: Measure, interval: Interval, tied_spellings: Mapping[int, Spellings]
) -> Measure:
    key = measure.printed_key_signature
    if key is not None:
        fifths = _fifths_after(
            key=key, semitones=interval.semitones, letters=interval.diatonic_steps
        )
        key = KeySignature(fifths=fifths)
    voices = tuple(
        _moved_voice(
            voice=voice,
            interval=interval,
            tied_spellings=tied_spellings.get(voice.voice_number, {}),
        )
        for voice in measure.voices
    )
    return replace(measure, printed_key_signature=key, voices=voices)


def _moved_voice(*, voice: Voice, interval: Interval, tied_spellings: Spellings) -> Voice:
    """What was read before a correction is not printed, so only the events move."""
    events = [_moved_event(event=event, interval=interval) for event in voice.events]
    # Only the first note of a bar can be the end of a tie from the bar before.
    if events:
        events[0] = _respelled_event(
            event=voice.events[0], moved_event=events[0], spellings=tied_spellings
        )
    return replace(voice, events=tuple(events), events_as_read=None)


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


def _respelled_event(*, event: Event, moved_event: Event, spellings: Spellings) -> Event:
    """The moved event, with the given spelling for each note whose old pitch is listed."""
    match moved_event:
        case Note():
            (note,) = notes_of_event(event)
            return replace(moved_event, pitch=spellings.get(note.pitch, moved_event.pitch))
        case Chord():
            notes = tuple(
                replace(moved_note, pitch=spellings.get(note.pitch, moved_note.pitch))
                for note, moved_note in zip(notes_of_event(event), moved_event.notes, strict=True)
            )
            return Chord(notes=notes)
        case Rest():
            return moved_event

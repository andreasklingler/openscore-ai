"""Every note of a score as it sounds: concert pitch, start, end and its neighbours in its line."""

from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise

from app.domain.score.element_id import ElementId
from app.domain.score.events import notes_of_event
from app.domain.score.instrument import Instrument
from app.domain.score.pitch import Pitch
from app.domain.score.score import Part, Score
from app.domain.score.score_position import MEASURE_START
from app.domain.score.signatures import KeySignature
from app.domain.score.transposition import concert_pitch, fifths_shift
from app.domain.score.views.effective_signatures import effective_signatures
from app.domain.score.views.timed_events import TimedEvent, timed_events

INSTRUMENTS_THAT_MAY_TRANSPOSE = frozenset(
    {
        Instrument.BASS_CLARINET,
        Instrument.CLARINET,
        Instrument.FLUGELHORN,
        Instrument.HORN,
        Instrument.SAXOPHONE,
        Instrument.TRUMPET,
    }
)
"""Without a known transposition, what these sound like is unknown."""


@dataclass(frozen=True, slots=True, kw_only=True, order=True)
class VoiceLineId:
    """One voice of one part, across all measures."""

    part_id: ElementId
    voice_number: int


@dataclass(frozen=True, slots=True, kw_only=True)
class SoundingNote:
    """One note at its place in time.

    Attributes:
        element_id: The note.
        line: The voice line it belongs to.
        key_fifths: The key that sounds where the note is, None without a key signature.
        measure_index: The measure it starts in.
        start: Offset from the start of that measure.
        end: Offset where it stops.
        pitch: The concert pitch.
        previous_pitch: The concert pitch of the event before it in its voice line, None after
            a rest or at the start of the line.
        next_pitch: The same for the event after it.
    """

    element_id: ElementId
    line: VoiceLineId
    key_fifths: int | None = None
    measure_index: int
    start: Fraction
    end: Fraction
    pitch: Pitch
    previous_pitch: Pitch | None = None
    next_pitch: Pitch | None = None


def sounding_notes(score: Score) -> tuple[SoundingNote, ...]:
    """Place every note whose sound and place in time are known.

    Left out are parts of instruments whose transposition is unknown, and voices that do not
    fill their bar as read, because the places of their notes are not reliable.
    """
    return tuple(
        note for part in score.parts if not _sound_is_unknown(part) for note in _notes_of_part(part)
    )


def _sound_is_unknown(part: Part) -> bool:
    return part.transposition is None and part.instrument in INSTRUMENTS_THAT_MAY_TRANSPOSE


@dataclass(frozen=True, slots=True, kw_only=True)
class _LineEvent:
    """One event of a voice line, its sounding key and whether its bar adds up."""

    timed_event: TimedEvent
    key_fifths: int | None
    is_placed_reliably: bool


def _notes_of_part(part: Part) -> list[SoundingNote]:
    signatures_per_measure = effective_signatures(part)
    notes: list[SoundingNote] = []
    for voice_line in timed_events(part):
        line_events: list[_LineEvent] = []
        for voice in voice_line.measures:
            signatures = signatures_per_measure[voice.measure_index]
            time_signature = signatures.time_signature
            key_fifths = _sounding_key_fifths(part=part, key_signature=signatures.key_signature)
            length = sum((event.length for event in voice.events), start=MEASURE_START)
            adds_up = time_signature is None or length == time_signature.measure_length()
            line_events.extend(
                _LineEvent(timed_event=event, key_fifths=key_fifths, is_placed_reliably=adds_up)
                for event in voice.events
            )
        line = VoiceLineId(part_id=part.element_id, voice_number=voice_line.voice_number)
        notes.extend(_notes_of_line(part=part, line=line, line_events=line_events))
    return notes


def _sounding_key_fifths(*, part: Part, key_signature: KeySignature | None) -> int | None:
    if key_signature is None:
        return None
    if part.transposition is None:
        return key_signature.fifths
    return key_signature.fifths + fifths_shift(part.transposition)


def _notes_of_line(
    *, part: Part, line: VoiceLineId, line_events: list[_LineEvent]
) -> list[SoundingNote]:
    pitches_per_event = [_concert_pitches(part=part, line_event=event) for event in line_events]
    previous_pitches = [(), *pitches_per_event]
    next_pitches = [pitches for _, pitches in pairwise([*pitches_per_event, ()])]
    next_pitches.append(())
    notes: list[SoundingNote] = []
    for index, line_event in enumerate(line_events):
        if not line_event.is_placed_reliably:
            continue
        timed_event = line_event.timed_event
        start = timed_event.position.offset
        for note, pitch in zip(
            notes_of_event(timed_event.event), pitches_per_event[index], strict=True
        ):
            notes.append(
                SoundingNote(
                    element_id=note.element_id,
                    line=line,
                    key_fifths=line_event.key_fifths,
                    measure_index=timed_event.position.measure_index,
                    start=start,
                    end=start + timed_event.length,
                    pitch=pitch,
                    previous_pitch=_only_pitch(previous_pitches[index]),
                    next_pitch=_only_pitch(next_pitches[index]),
                )
            )
    return notes


def _concert_pitches(*, part: Part, line_event: _LineEvent) -> tuple[Pitch, ...]:
    return tuple(
        concert_pitch(note.pitch, transposition=part.transposition)
        for note in notes_of_event(line_event.timed_event.event)
    )


def _only_pitch(pitches: tuple[Pitch, ...]) -> Pitch | None:
    """The pitch of a single note; a chord or a rest gives no line to follow."""
    return pitches[0] if len(pitches) == 1 else None

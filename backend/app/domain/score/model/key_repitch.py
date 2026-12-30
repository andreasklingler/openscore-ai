"""The notes of a bar read in one key, as they are in another.

A note altered as the old key has it gets the alteration of the new key; any other accidental
stays.
"""

from dataclasses import dataclass, replace

from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.basics.signatures import KeySignature
from app.domain.score.instruments.staff_position import alteration_in_key
from app.domain.score.model.events import Chord, Event, Note, Rest
from app.domain.score.model.measure import Measure, Voice


@dataclass(frozen=True, slots=True, kw_only=True)
class KeyRepitch:
    """From which key to which the notes go.

    Attributes:
        old_key: The key the notes were read with; none is as no sharps or flats.
        new_key: The key they get.
        kept_ids: The notes to leave alone.
    """

    old_key: KeySignature | None
    new_key: KeySignature
    kept_ids: frozenset[ElementId]


def measure_in_key(*, measure: Measure, key_repitch: KeyRepitch) -> Measure:
    """The bar with its notes, and the other readings offered for them, in the new key."""
    voices = tuple(_voice_in_key(voice=voice, key_repitch=key_repitch) for voice in measure.voices)
    return replace(measure, voices=voices)


def _voice_in_key(*, voice: Voice, key_repitch: KeyRepitch) -> Voice:
    """Also what was read before an automatic correction, so that it can be restored."""
    events_as_read = voice.events_as_read
    if events_as_read is not None:
        events_as_read = _events_in_key(events=events_as_read, key_repitch=key_repitch)
    events = _events_in_key(events=voice.events, key_repitch=key_repitch)
    return replace(voice, events=events, events_as_read=events_as_read)


def _events_in_key(*, events: tuple[Event, ...], key_repitch: KeyRepitch) -> tuple[Event, ...]:
    return tuple(_event_in_key(event=event, key_repitch=key_repitch) for event in events)


def _event_in_key(*, event: Event, key_repitch: KeyRepitch) -> Event:
    match event:
        case Note():
            return _note_in_key(note=event, key_repitch=key_repitch)
        case Chord():
            notes = tuple(_note_in_key(note=note, key_repitch=key_repitch) for note in event.notes)
            return Chord(notes=notes)
        case Rest():
            return event


def _note_in_key(*, note: Note, key_repitch: KeyRepitch) -> Note:
    if note.element_id in key_repitch.kept_ids:
        return note
    alternatives = tuple(
        replace(
            alternative,
            reading=replace(
                alternative.reading,
                pitch=_pitch_in_key(pitch=alternative.reading.pitch, key_repitch=key_repitch),
            ),
        )
        if isinstance(alternative.reading, NoteReading)
        else alternative
        for alternative in note.provenance.alternative_readings
    )
    return replace(
        note,
        pitch=_pitch_in_key(pitch=note.pitch, key_repitch=key_repitch),
        provenance=replace(note.provenance, alternative_readings=alternatives),
    )


def _pitch_in_key(*, pitch: Pitch, key_repitch: KeyRepitch) -> Pitch:
    old_alteration = alteration_in_key(step=pitch.step, key_signature=key_repitch.old_key)
    if pitch.alteration != old_alteration:
        return pitch
    new_alteration = alteration_in_key(step=pitch.step, key_signature=key_repitch.new_key)
    return replace(pitch, alteration=new_alteration)

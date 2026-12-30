"""The notes of a bar read in one key, as they are in another.

A note altered as the old key has it gets the alteration of the new key; any other accidental
stays.
"""

from dataclasses import dataclass, replace

from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.model.events import Chord, Event, Note, Rest
from app.domain.score.model.measure import Measure, Voice

_STEPS_IN_ORDER_OF_SHARPS = (Step.F, Step.C, Step.G, Step.D, Step.A, Step.E, Step.B)


@dataclass(frozen=True, slots=True, kw_only=True)
class KeyRepitch:
    """From which key to which the notes go.

    Attributes:
        old_fifths: The sharps or flats the notes were read with.
        new_fifths: The sharps or flats of the key they get.
        kept_ids: The notes to leave alone.
    """

    old_fifths: int
    new_fifths: int
    kept_ids: frozenset[ElementId]


def alteration_in_key(*, step: Step, fifths: int) -> int:
    """What the key signature does to a step, also past seven sharps or flats."""
    step_count = len(_STEPS_IN_ORDER_OF_SHARPS)
    position = _STEPS_IN_ORDER_OF_SHARPS.index(step)
    return (fifths - position + step_count - 1) // step_count


def measure_in_key(*, measure: Measure, key_repitch: KeyRepitch) -> Measure:
    """The bar with its notes, and the other readings offered for them, in the new key."""
    voices = tuple(_voice_in_key(voice=voice, key_repitch=key_repitch) for voice in measure.voices)
    return replace(measure, voices=voices)


def _voice_in_key(*, voice: Voice, key_repitch: KeyRepitch) -> Voice:
    events = tuple(_event_in_key(event=event, key_repitch=key_repitch) for event in voice.events)
    return replace(voice, events=events)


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
    old_alteration = alteration_in_key(step=pitch.step, fifths=key_repitch.old_fifths)
    if pitch.alteration != old_alteration:
        return pitch
    new_alteration = alteration_in_key(step=pitch.step, fifths=key_repitch.new_fifths)
    return replace(pitch, alteration=new_alteration)

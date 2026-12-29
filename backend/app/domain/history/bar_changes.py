"""Which bars of which voices differ between two scores."""

from dataclasses import dataclass
from itertools import chain

from app.domain.score.basics.element_id import VoiceId, voice_id_of_bar
from app.domain.score.basics.provenance import EventReading
from app.domain.score.marks.lyrics import written_syllable
from app.domain.score.model.events import Note, Rest, notes_and_rests_of_event, reading_of
from app.domain.score.model.measure import Voice
from app.domain.score.model.score import Score, voices_by_id


@dataclass(frozen=True, slots=True, kw_only=True)
class BarPlace:
    """One bar of one voice, as the user knows it."""

    voice_id: VoiceId
    part_name: str
    bar_name: str
    """The printed bar number, or the position in the part counted from 1."""
    voice_number: int


@dataclass(frozen=True, slots=True, kw_only=True)
class NoteText:
    """What one note or rest says, with the syllable it is sung on."""

    reading: EventReading
    syllable: str
    """The first verse with its hyphens; empty if none."""


@dataclass(frozen=True, slots=True, kw_only=True)
class BarChange:
    """What one bar of one voice said before and after."""

    place: BarPlace
    before: tuple[NoteText, ...]
    after: tuple[NoteText, ...]


def bar_changes(*, before: Score, after: Score) -> tuple[BarChange, ...]:
    """The bars of voices whose notes, rests or words differ, in the order of the score.

    A bar that only one of the two scores has reads as empty in the other.
    """
    old_voices = voices_by_id(before)
    new_voices = voices_by_id(after)
    changes: list[BarChange] = []
    for place in _bar_places_of_either(before=before, after=after):
        old_notes = _notes(old_voices.get(place.voice_id))
        new_notes = _notes(new_voices.get(place.voice_id))
        # A confidence alone is no change the user would see.
        if old_notes != new_notes:
            changes.append(BarChange(place=place, before=old_notes, after=new_notes))
    return tuple(changes)


def _bar_places_of_either(*, before: Score, after: Score) -> list[BarPlace]:
    """The places of `after`, then those only `before` has."""
    places = _bar_places(after)
    voice_ids = {place.voice_id for place in places}
    places.extend(place for place in _bar_places(before) if place.voice_id not in voice_ids)
    return places


def _bar_places(score: Score) -> list[BarPlace]:
    places: list[BarPlace] = []
    for part in score.parts:
        for measure in part.measures:
            bar_name = measure.printed_number or str(measure.index + 1)
            places.extend(
                BarPlace(
                    voice_id=voice_id_of_bar(
                        measure_id=measure.element_id, voice_number=voice.voice_number
                    ),
                    part_name=part.name,
                    bar_name=bar_name,
                    voice_number=voice.voice_number,
                )
                for voice in measure.voices
            )
    return places


def _notes(voice: Voice | None) -> tuple[NoteText, ...]:
    if voice is None:
        return ()
    elements = chain.from_iterable(map(notes_and_rests_of_event, voice.events))
    return tuple(map(_note_text, elements))


def _note_text(element: Note | Rest) -> NoteText:
    lyrics = element.lyrics if isinstance(element, Note) else ()
    return NoteText(reading=reading_of(element), syllable=written_syllable(lyrics))

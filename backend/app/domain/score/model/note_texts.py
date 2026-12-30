"""What the notes and rests of a voice say, without how sure the reading was."""

from dataclasses import dataclass
from itertools import chain
from typing import override

from app.domain.score.basics.provenance import EventReading
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.lyrics import written_syllable
from app.domain.score.model.events import (
    Note,
    Rest,
    articulations_of,
    notes_and_rests_of_event,
    reading_of,
)
from app.domain.score.model.measure import Voice


@dataclass(frozen=True, slots=True, kw_only=True)
class NoteText:
    """What one note or rest says, with its syllable and articulations."""

    reading: EventReading
    syllable: str
    """The first verse with its hyphens; empty if none."""
    articulations: tuple[Articulation, ...]

    @override
    def __repr__(self) -> str:
        """Without marks as before there were any: stored fingerprints are hashes of this."""
        marks = f", articulations={self.articulations!r}" if self.articulations else ""
        return f"NoteText(reading={self.reading!r}, syllable={self.syllable!r}{marks})"


def note_texts(voice: Voice) -> tuple[NoteText, ...]:
    """What the user sees of each note and rest of the voice, in order."""
    elements = chain.from_iterable(map(notes_and_rests_of_event, voice.events))
    return tuple(map(_note_text, elements))


def _note_text(element: Note | Rest) -> NoteText:
    lyrics = element.lyrics if isinstance(element, Note) else ()
    return NoteText(
        reading=reading_of(element),
        syllable=written_syllable(lyrics),
        articulations=articulations_of(element),
    )

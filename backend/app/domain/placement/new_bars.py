"""Turn the bars of an added scan into bars of the score: new ids, new page numbers.

The pages of an added scan become further pages of the job. Its notes get ids from a range of
the scan's own, so nothing stored about an old note can be taken to be about a new one.
"""

from dataclasses import dataclass, replace

from app.domain.score.basics.element_id import ElementId, element_id_from_text
from app.domain.score.basics.provenance import MAIN_SOURCE_NUMBER, Provenance
from app.domain.score.marks.spanners import Spanner
from app.domain.score.model.events import Chord, Event, Note, Rest
from app.domain.score.model.measure import Voice
from app.domain.score.model.score import Part

# Event positions of an added scan start at a thousand times its source number.
_EVENT_NUMBERS_PER_SOURCE = 1000


@dataclass(frozen=True, slots=True, kw_only=True)
class NewPlace:
    """Where in the score a measure of the scan goes."""

    measure_id: ElementId
    job_page_number: int
    source_number: int
    """Which of the job's PDFs the scan is, 2 or higher."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AddedVoices:
    """Voices of one measure of the scan as voices of the score."""

    voices: tuple[Voice, ...]
    new_ids: dict[ElementId, ElementId]
    """The id every note and rest of the scan got."""


def added_voices(*, voices: tuple[Voice, ...], place: NewPlace) -> AddedVoices:
    """The scan's voices as they are numbered and placed in the given measure.

    What was read before an automatic bar correction is left behind: the added voice is taken
    as it stands.
    """
    renaming = _Renaming(place=place)
    renamed = tuple(renaming.voice(voice) for voice in voices)
    return AddedVoices(voices=renamed, new_ids=renaming.new_ids)


def added_provenance(*, scan_provenance: Provenance, job_page_number: int) -> Provenance:
    """The place on the scan's page, as a page of the job's own sheet."""
    return replace(scan_provenance, page_number=job_page_number, source_number=MAIN_SOURCE_NUMBER)


def added_spanners(*, scan_part: Part, new_ids: dict[ElementId, ElementId]) -> tuple[Spanner, ...]:
    """The scan's slurs and hairpins whose two ends were added to the score."""
    spanners: list[Spanner] = []
    for spanner in scan_part.spanners:
        has_both_ends = spanner.start_element_id in new_ids and spanner.end_element_id in new_ids
        if has_both_ends:
            moved = replace(
                spanner,
                start_element_id=new_ids[spanner.start_element_id],
                end_element_id=new_ids[spanner.end_element_id],
            )
            spanners.append(moved)
    return tuple(spanners)


class _Renaming:
    """Copies the voices of one measure and remembers the new ids."""

    def __init__(self, *, place: NewPlace) -> None:
        self._place = place
        self._first_event_number = place.source_number * _EVENT_NUMBERS_PER_SOURCE + 1
        self.new_ids: dict[ElementId, ElementId] = {}

    def voice(self, voice: Voice) -> Voice:
        events: list[Event] = []
        for event_number, event in enumerate(voice.events, start=self._first_event_number):
            event_id = element_id_from_text(
                f"{self._place.measure_id}-v{voice.voice_number}-e{event_number}"
            )
            events.append(self._event(event=event, event_id=event_id))
        return replace(voice, events=tuple(events), events_as_read=None)

    def _event(self, *, event: Event, event_id: ElementId) -> Event:
        if isinstance(event, Chord):
            notes: list[Note] = []
            for number, note in enumerate(event.notes, start=1):
                note_id = element_id_from_text(f"{event_id}-n{number}")
                notes.append(self._note(note=note, element_id=note_id))
            return replace(event, notes=tuple(notes))
        if isinstance(event, Note):
            return self._note(note=event, element_id=event_id)
        return self._rest(rest=event, element_id=event_id)

    def _note(self, *, note: Note, element_id: ElementId) -> Note:
        self.new_ids[note.element_id] = element_id
        return replace(note, element_id=element_id, provenance=self._provenance(note.provenance))

    def _rest(self, *, rest: Rest, element_id: ElementId) -> Rest:
        self.new_ids[rest.element_id] = element_id
        return replace(rest, element_id=element_id, provenance=self._provenance(rest.provenance))

    def _provenance(self, provenance: Provenance) -> Provenance:
        return added_provenance(
            scan_provenance=provenance, job_page_number=self._place.job_page_number
        )

"""Turn the bars of an added scan into bars of the score: new ids, new page numbers.

The pages of an added scan become further pages of the job. Its notes get ids no earlier bar
has used, so nothing stored about an old note can be taken to be about a new one.
"""

from dataclasses import dataclass, replace

from app.domain.score.basics.element_id import ElementId, element_id_from_text
from app.domain.score.basics.provenance import MAIN_SOURCE_NUMBER, Provenance
from app.domain.score.marks.spanners import Spanner
from app.domain.score.model.events import Chord, Event, Note, Rest
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part

# Event positions of an added scan start at a thousand times its source number.
_EVENT_NUMBERS_PER_SOURCE = 1000


@dataclass(frozen=True, slots=True, kw_only=True)
class AddedMeasure:
    """One measure of the scan as a measure of the score."""

    measure: Measure
    new_ids: dict[ElementId, ElementId]
    """The id every note and rest of the scan got."""


@dataclass(frozen=True, slots=True, kw_only=True)
class NewPlace:
    """Where in the score a measure of the scan goes."""

    measure_id: ElementId
    job_page_number: int


def added_measure(*, scan_measure: Measure, place: NewPlace) -> AddedMeasure:
    """The scan's measure under the given id, as read on the given page of the job."""
    renaming = _Renaming(place=place, source_number=scan_measure.provenance.source_number)
    voices = tuple(renaming.voice(voice) for voice in scan_measure.voices)
    measure = replace(
        scan_measure,
        element_id=place.measure_id,
        voices=voices,
        directions=(),
        provenance=renaming.provenance(scan_measure.provenance),
    )
    return AddedMeasure(measure=measure, new_ids=renaming.new_ids)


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

    def __init__(self, *, place: NewPlace, source_number: int) -> None:
        self._place = place
        self._first_event_number = source_number * _EVENT_NUMBERS_PER_SOURCE + 1
        self.new_ids: dict[ElementId, ElementId] = {}

    def voice(self, voice: Voice) -> Voice:
        events: list[Event] = []
        for event_number, event in enumerate(voice.events, start=self._first_event_number):
            event_id = element_id_from_text(
                f"{self._place.measure_id}-v{voice.voice_number}-e{event_number}"
            )
            events.append(self._event(event=event, event_id=event_id))
        return replace(voice, events=tuple(events), events_as_read=None)

    def provenance(self, provenance: Provenance) -> Provenance:
        return replace(
            provenance,
            page_number=self._place.job_page_number,
            source_number=MAIN_SOURCE_NUMBER,
        )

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
        return replace(note, element_id=element_id, provenance=self.provenance(note.provenance))

    def _rest(self, *, rest: Rest, element_id: ElementId) -> Rest:
        self.new_ids[rest.element_id] = element_id
        return replace(rest, element_id=element_id, provenance=self.provenance(rest.provenance))

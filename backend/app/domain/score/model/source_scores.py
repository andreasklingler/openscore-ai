"""Mark a score as read from a part sheet, so it never gets mixed up with the full score.

A part sheet has its own page numbers, so its elements could get the same ids as elements of
the full score. Their ids get the source as a prefix (`S2-P1-pg3-m2`) and their provenance
names the source.
"""

from dataclasses import replace

from app.domain.score.basics.element_id import (
    ElementId,
    element_id_from_text,
)
from app.domain.score.basics.provenance import (
    FIRST_PART_SHEET_SOURCE_NUMBER,
    Provenance,
)
from app.domain.score.marks.spanners import (
    Spanner,
    UnpairedSpannerEnd,
)
from app.domain.score.model.events import (
    Chord,
    Event,
    Note,
    Rest,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from app.domain.shared.validation import (
    require_at_least,
)


def score_as_source(*, score: Score, source_number: int) -> Score:
    """Return `score` with every element id prefixed and every provenance naming the source.

    Args:
        score: A score as assembled from a part sheet's pages.
        source_number: Which of the job's PDFs the sheet is, 2 or higher.
    """
    require_at_least(
        field_name="source_number", value=source_number, minimum=FIRST_PART_SHEET_SOURCE_NUMBER
    )
    marker = _SourceMarker(source_number=source_number)
    return replace(score, parts=tuple(marker.marked_part(part) for part in score.parts))


class _SourceMarker:
    """Copies score elements into one source."""

    def __init__(self, *, source_number: int) -> None:
        self._source_number = source_number

    def marked_id(self, element_id: ElementId) -> ElementId:
        return element_id_from_text(f"S{self._source_number}-{element_id}")

    def marked_part(self, part: Part) -> Part:
        shares_staff_with = part.shares_staff_with
        return replace(
            part,
            element_id=self.marked_id(part.element_id),
            shares_staff_with=(
                None if shares_staff_with is None else self.marked_id(shares_staff_with)
            ),
            measures=tuple(self._marked_measure(measure) for measure in part.measures),
            spanners=tuple(self._marked_spanner(spanner) for spanner in part.spanners),
            unpaired_spanner_ends=tuple(
                self._marked_unpaired_end(unpaired_end)
                for unpaired_end in part.unpaired_spanner_ends
            ),
        )

    def _marked_measure(self, measure: Measure) -> Measure:
        return replace(
            measure,
            element_id=self.marked_id(measure.element_id),
            voices=tuple(self._marked_voice(voice) for voice in measure.voices),
            provenance=self._marked_provenance(measure.provenance),
        )

    def _marked_voice(self, voice: Voice) -> Voice:
        events_as_read = voice.events_as_read
        return replace(
            voice,
            events=tuple(self._marked_event(event) for event in voice.events),
            events_as_read=(
                None
                if events_as_read is None
                else tuple(self._marked_event(event) for event in events_as_read)
            ),
        )

    def _marked_event(self, event: Event) -> Event:
        if isinstance(event, Chord):
            return replace(event, notes=tuple(self._marked_note(note) for note in event.notes))
        if isinstance(event, Note):
            return self._marked_note(event)
        return self._marked_rest(event)

    def _marked_note(self, note: Note) -> Note:
        return replace(
            note,
            element_id=self.marked_id(note.element_id),
            provenance=self._marked_provenance(note.provenance),
        )

    def _marked_rest(self, rest: Rest) -> Rest:
        return replace(
            rest,
            element_id=self.marked_id(rest.element_id),
            provenance=self._marked_provenance(rest.provenance),
        )

    def _marked_provenance(self, provenance: Provenance) -> Provenance:
        return replace(provenance, source_number=self._source_number)

    def _marked_spanner(self, spanner: Spanner) -> Spanner:
        return replace(
            spanner,
            start_element_id=self.marked_id(spanner.start_element_id),
            end_element_id=self.marked_id(spanner.end_element_id),
        )

    def _marked_unpaired_end(self, unpaired_end: UnpairedSpannerEnd) -> UnpairedSpannerEnd:
        return replace(unpaired_end, element_id=self.marked_id(unpaired_end.element_id))

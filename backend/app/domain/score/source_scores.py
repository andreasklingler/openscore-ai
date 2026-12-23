"""Mark a score as read from a part sheet, so it never gets mixed up with the full score.

A part sheet has its own page numbers, so its elements could get the same ids as elements of
the full score. Their ids get the source as a prefix (`S2-P1-pg3-m2`) and their provenance
names the source.
"""

from dataclasses import replace

from app.domain.score.element_id import ElementId, element_id_from_text
from app.domain.score.events import Chord, Event, Note, Rest
from app.domain.score.measure import Measure, Voice
from app.domain.score.provenance import MAIN_SOURCE_NUMBER, Provenance
from app.domain.score.score import Part, Score
from app.domain.score.spanners import Spanner, UnpairedSpannerEnd
from app.domain.validation import require_at_least


def score_as_source(*, score: Score, source_number: int) -> Score:
    """Return `score` with every element id prefixed and every provenance naming the source.

    Args:
        score: A score as assembled from a part sheet's pages.
        source_number: Which of the job's PDFs the sheet is, 2 or higher.
    """
    require_at_least(
        field_name="source_number", value=source_number, minimum=MAIN_SOURCE_NUMBER + 1
    )
    marker = _SourceMarker(source_number=source_number)
    return replace(score, parts=tuple(marker.part(part) for part in score.parts))


class _SourceMarker:
    """Copies score elements into one source."""

    def __init__(self, *, source_number: int) -> None:
        self._source_number = source_number

    def element_id(self, element_id: ElementId) -> ElementId:
        return element_id_from_text(f"S{self._source_number}-{element_id}")

    def part(self, part: Part) -> Part:
        shares_staff_with = part.shares_staff_with
        return replace(
            part,
            element_id=self.element_id(part.element_id),
            shares_staff_with=(
                None if shares_staff_with is None else self.element_id(shares_staff_with)
            ),
            measures=tuple(self._measure(measure) for measure in part.measures),
            spanners=tuple(self._spanner(spanner) for spanner in part.spanners),
            unpaired_spanner_ends=tuple(
                self._unpaired_end(unpaired_end) for unpaired_end in part.unpaired_spanner_ends
            ),
        )

    def _measure(self, measure: Measure) -> Measure:
        return replace(
            measure,
            element_id=self.element_id(measure.element_id),
            voices=tuple(self._voice(voice) for voice in measure.voices),
            provenance=self._provenance(measure.provenance),
        )

    def _voice(self, voice: Voice) -> Voice:
        events_as_read = voice.events_as_read
        return replace(
            voice,
            events=tuple(self._event(event) for event in voice.events),
            events_as_read=(
                None
                if events_as_read is None
                else tuple(self._event(event) for event in events_as_read)
            ),
        )

    def _event(self, event: Event) -> Event:
        if isinstance(event, Chord):
            return replace(event, notes=tuple(self._note(note) for note in event.notes))
        if isinstance(event, Note):
            return self._note(event)
        return self._rest(event)

    def _note(self, note: Note) -> Note:
        return replace(
            note,
            element_id=self.element_id(note.element_id),
            provenance=self._provenance(note.provenance),
        )

    def _rest(self, rest: Rest) -> Rest:
        return replace(
            rest,
            element_id=self.element_id(rest.element_id),
            provenance=self._provenance(rest.provenance),
        )

    def _provenance(self, provenance: Provenance) -> Provenance:
        return replace(provenance, source_number=self._source_number)

    def _spanner(self, spanner: Spanner) -> Spanner:
        return replace(
            spanner,
            start_element_id=self.element_id(spanner.start_element_id),
            end_element_id=self.element_id(spanner.end_element_id),
        )

    def _unpaired_end(self, unpaired_end: UnpairedSpannerEnd) -> UnpairedSpannerEnd:
        return replace(unpaired_end, element_id=self.element_id(unpaired_end.element_id))

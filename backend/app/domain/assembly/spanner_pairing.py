"""Pair the written ends of slurs and hairpins into the spanners of one part.

Ends are paired within a voice line, in reading order, so a slur or hairpin may run on across
bar lines, systems and pages. An end without its partner is returned apart, for the review.
No slur reaches across a
rest, so one missed end cannot stretch a slur through the piece, and nothing reaches across a
page that was not read. Pure domain code without I/O.
"""

from dataclasses import dataclass, field

from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.marks.spanners import (
    Spanner,
    SpannerEndKind,
    SpannerKind,
    UnpairedSpannerEnd,
)
from app.domain.score.model.events import (
    Rest,
    notes_and_rests_of_event,
)
from app.domain.score.model.measure import (
    Voice,
)
from app.domain.sheet.pages import (
    PageMeasure,
    TranscribedPage,
)

_HAIRPIN_KIND_BY_START = {
    SpannerEndKind.CRESCENDO_START: SpannerKind.CRESCENDO,
    SpannerEndKind.DIMINUENDO_START: SpannerKind.DIMINUENDO,
}


_START_KIND_BY_HAIRPIN = {kind: start for start, kind in _HAIRPIN_KIND_BY_START.items()}


@dataclass(frozen=True, slots=True, kw_only=True)
class PairedSpannerEnds:
    """The ends of one part, sorted into spanners and ends without a partner.

    Attributes:
        spanners: The slurs and hairpins, in the order they end, each once.
        unpaired_ends: The starts and ends that found no partner, each once.
    """

    spanners: tuple[Spanner, ...]
    unpaired_ends: tuple[UnpairedSpannerEnd, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _OpenHairpin:
    kind: SpannerKind
    start_element_id: ElementId


@dataclass(slots=True, kw_only=True)
class _OpenEnds:
    """What has started on one voice line and not ended yet. Slurs may nest."""

    slur_start_ids: list[ElementId] = field(default_factory=list[ElementId])
    hairpin: _OpenHairpin | None = None
    unpaired_ends: list[UnpairedSpannerEnd] = field(default_factory=list[UnpairedSpannerEnd])

    def give_up_slurs(self) -> None:
        """No open slur can end any more."""
        self.unpaired_ends.extend(
            UnpairedSpannerEnd(element_id=element_id, kind=SpannerEndKind.SLUR_START)
            for element_id in self.slur_start_ids
        )
        self.slur_start_ids.clear()

    def give_up_hairpin(self) -> None:
        """The open hairpin, if any, cannot end any more."""
        if self.hairpin is None:
            return
        kind = _START_KIND_BY_HAIRPIN[self.hairpin.kind]
        unpaired = UnpairedSpannerEnd(element_id=self.hairpin.start_element_id, kind=kind)
        self.unpaired_ends.append(unpaired)
        self.hairpin = None

    def give_up_all(self) -> tuple[UnpairedSpannerEnd, ...]:
        """Give up what is open and return every end without a partner."""
        self.give_up_slurs()
        self.give_up_hairpin()
        return tuple(self.unpaired_ends)


@dataclass(frozen=True, slots=True, kw_only=True)
class _EventEnds:
    """The ends written at one event."""

    element_id: ElementId
    kinds: tuple[SpannerEndKind, ...]


def pair_spanner_ends(pages: list[TranscribedPage]) -> PairedSpannerEnds:
    """Pair the ends of the slurs and hairpins of one part.

    Args:
        pages: The part's measures of every read page, in page order.

    Returns:
        The spanners and the ends without a partner.
    """
    spanners: list[Spanner] = []
    unpaired_ends: list[UnpairedSpannerEnd] = []
    open_ends_by_voice: dict[int, _OpenEnds] = {}
    previous_page_number: int | None = None
    for page in pages:
        if previous_page_number is not None and page.page_number != previous_page_number + 1:
            unpaired_ends.extend(_give_up(open_ends_by_voice))
        previous_page_number = page.page_number
        for measure in page.measures:
            for voice in measure.voices:
                open_ends = open_ends_by_voice.setdefault(voice.voice_number, _OpenEnds())
                for event_index, event in enumerate(voice.events):
                    if isinstance(event, Rest):
                        open_ends.give_up_slurs()
                    event_ends = _ends_of_event(
                        measure=measure, voice=voice, event_index=event_index
                    )
                    spanners.extend(_close_and_open(open_ends=open_ends, event_ends=event_ends))
    unpaired_ends.extend(_give_up(open_ends_by_voice))
    return PairedSpannerEnds(
        spanners=tuple(dict.fromkeys(spanners)),
        unpaired_ends=tuple(dict.fromkeys(unpaired_ends)),
    )


def _give_up(open_ends_by_voice: dict[int, _OpenEnds]) -> list[UnpairedSpannerEnd]:
    """Empty every voice line and return its ends without a partner."""
    unpaired_ends = [
        unpaired
        for open_ends in open_ends_by_voice.values()
        for unpaired in open_ends.give_up_all()
    ]
    open_ends_by_voice.clear()
    return unpaired_ends


def _ends_of_event(*, measure: PageMeasure, voice: Voice, event_index: int) -> _EventEnds:
    """The ends written at one event, each once; a chord stands by its first note."""
    kinds = dict.fromkeys(
        spanner_end.kind
        for spanner_end in measure.spanner_ends
        if spanner_end.voice_number == voice.voice_number and spanner_end.event_index == event_index
    )
    element_id = notes_and_rests_of_event(voice.events[event_index])[0].element_id
    return _EventEnds(element_id=element_id, kinds=tuple(kinds))


def _close_and_open(*, open_ends: _OpenEnds, event_ends: _EventEnds) -> list[Spanner]:
    """Take the ends of one event: first close what is open, then open what starts here.

    A hairpin end that closed nothing closes a hairpin that starts on this same note.
    """
    element_id = event_ends.element_id
    closed: list[Spanner] = []
    if SpannerEndKind.SLUR_END in event_ends.kinds:
        if open_ends.slur_start_ids:
            start_id = open_ends.slur_start_ids.pop()
            slur = Spanner(
                kind=SpannerKind.SLUR, start_element_id=start_id, end_element_id=element_id
            )
            closed.append(slur)
        else:
            unpaired = UnpairedSpannerEnd(element_id=element_id, kind=SpannerEndKind.SLUR_END)
            open_ends.unpaired_ends.append(unpaired)
    has_unused_hairpin_end = SpannerEndKind.HAIRPIN_END in event_ends.kinds
    if has_unused_hairpin_end and open_ends.hairpin is not None:
        closed.append(_closed_hairpin(hairpin=open_ends.hairpin, end_element_id=element_id))
        open_ends.hairpin = None
        has_unused_hairpin_end = False
    if SpannerEndKind.SLUR_START in event_ends.kinds:
        open_ends.slur_start_ids.append(element_id)
    for kind in event_ends.kinds:
        hairpin_kind = _HAIRPIN_KIND_BY_START.get(kind)
        if hairpin_kind is not None:
            open_ends.give_up_hairpin()
            open_ends.hairpin = _OpenHairpin(kind=hairpin_kind, start_element_id=element_id)
    if has_unused_hairpin_end and open_ends.hairpin is not None:
        closed.append(_closed_hairpin(hairpin=open_ends.hairpin, end_element_id=element_id))
        open_ends.hairpin = None
        has_unused_hairpin_end = False
    if has_unused_hairpin_end:
        unpaired = UnpairedSpannerEnd(element_id=element_id, kind=SpannerEndKind.HAIRPIN_END)
        open_ends.unpaired_ends.append(unpaired)
    return closed


def _closed_hairpin(*, hairpin: _OpenHairpin, end_element_id: ElementId) -> Spanner:
    return Spanner(
        kind=hairpin.kind,
        start_element_id=hairpin.start_element_id,
        end_element_id=end_element_id,
    )

"""Pair the written ends of slurs and hairpins into the spanners of one part.

Ends are paired within a voice line, in reading order, so a slur or hairpin may run on across
bar lines, systems and pages. An end without its partner is returned apart, for the review.
No slur reaches across a
rest, so one missed end cannot stretch a slur through the piece, and nothing reaches across a
page that was not read. Pure domain code without I/O.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import chain

from app.domain.score.basics.element_id import ElementId
from app.domain.score.marks.spanners import Spanner, SpannerEndKind, SpannerKind, UnpairedSpannerEnd
from app.domain.score.model.events import Event, Rest, notes_and_rests_of_event
from app.domain.score.model.measure import Voice
from app.domain.sheet.pages import PageMeasure, SpannerEnd, TranscribedPage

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

    def close_slur(self, element_id: ElementId) -> list[Spanner]:
        """End the slur opened last; without an open slur the end has no partner."""
        if not self.slur_start_ids:
            self.miss_start(element_id=element_id, kind=SpannerEndKind.SLUR_END)
            return []
        start_id = self.slur_start_ids.pop()
        return [
            Spanner(kind=SpannerKind.SLUR, start_element_id=start_id, end_element_id=element_id)
        ]

    def open_starts(self, event_ends: "_EventEnds") -> None:
        """Open the slur and hairpins that start at an event."""
        element_id = event_ends.element_id
        if SpannerEndKind.SLUR_START in event_ends.kinds:
            self.slur_start_ids.append(element_id)
        for kind in event_ends.kinds:
            self._open_hairpin(element_id=element_id, kind=kind)

    def close_hairpin(self, end_element_id: ElementId) -> list[Spanner]:
        """End the open hairpin, if there is one."""
        if self.hairpin is None:
            return []
        spanner = Spanner(
            kind=self.hairpin.kind,
            start_element_id=self.hairpin.start_element_id,
            end_element_id=end_element_id,
        )
        self.hairpin = None
        return [spanner]

    def miss_start(self, *, element_id: ElementId, kind: SpannerEndKind) -> None:
        """Note an end whose start was not found."""
        self.unpaired_ends.append(UnpairedSpannerEnd(element_id=element_id, kind=kind))

    def _open_hairpin(self, *, element_id: ElementId, kind: SpannerEndKind) -> None:
        hairpin_kind = _HAIRPIN_KIND_BY_START.get(kind)
        if hairpin_kind is None:
            return
        self.give_up_hairpin()
        self.hairpin = _OpenHairpin(kind=hairpin_kind, start_element_id=element_id)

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


@dataclass(frozen=True, slots=True, kw_only=True)
class _EventPlace:
    """Where an event stands."""

    measure: PageMeasure
    voice: Voice
    event_index: int
    event: Event


def pair_spanner_ends(pages: list[TranscribedPage]) -> PairedSpannerEnds:
    """Pair the ends of the slurs and hairpins of one part.

    Args:
        pages: The part's measures of every read page, in page order.

    Returns:
        The spanners and the ends without a partner.
    """
    spanners: list[Spanner] = []
    unpaired_ends: list[UnpairedSpannerEnd] = []
    for run in _runs_of_following_pages(pages):
        paired_in_run = _paired_ends_of_run(run)
        spanners.extend(paired_in_run.spanners)
        unpaired_ends.extend(paired_in_run.unpaired_ends)
    return PairedSpannerEnds(
        spanners=tuple(dict.fromkeys(spanners)),
        unpaired_ends=tuple(dict.fromkeys(unpaired_ends)),
    )


def _runs_of_following_pages(pages: list[TranscribedPage]) -> list[list[TranscribedPage]]:
    """Split the pages where one was not read: nothing reaches across it."""
    runs: list[list[TranscribedPage]] = []
    for page in pages:
        follows_previous = bool(runs) and page.page_number == runs[-1][-1].page_number + 1
        if follows_previous:
            runs[-1].append(page)
        else:
            runs.append([page])
    return runs


def _paired_ends_of_run(pages: list[TranscribedPage]) -> PairedSpannerEnds:
    """A slur or hairpin ends on the voice line it starts on."""
    open_ends_by_voice = _open_ends_of_voices(pages)
    spanners: list[Spanner] = []
    for place in _event_places(pages):
        open_ends = open_ends_by_voice[place.voice.voice_number]
        if isinstance(place.event, Rest):
            open_ends.give_up_slurs()
        spanners.extend(_close_and_open(open_ends=open_ends, event_ends=_ends_at(place)))
    unpaired_ends: list[UnpairedSpannerEnd] = []
    for open_ends in open_ends_by_voice.values():
        unpaired_ends.extend(open_ends.give_up_all())
    return PairedSpannerEnds(spanners=tuple(spanners), unpaired_ends=tuple(unpaired_ends))


def _open_ends_of_voices(pages: list[TranscribedPage]) -> dict[int, _OpenEnds]:
    """Nothing open yet, for every voice line in the order it first appears.

    The order matters: unpaired ends are reported voice line by voice line.
    """
    open_ends_by_voice: dict[int, _OpenEnds] = {}
    for measure in chain.from_iterable(page.measures for page in pages):
        for voice in measure.voices:
            open_ends_by_voice.setdefault(voice.voice_number, _OpenEnds())
    return open_ends_by_voice


def _event_places(pages: list[TranscribedPage]) -> Iterator[_EventPlace]:
    """Every event of the pages, in reading order."""
    measures = chain.from_iterable(page.measures for page in pages)
    for measure in measures:
        for voice in measure.voices:
            yield from (
                _EventPlace(measure=measure, voice=voice, event_index=event_index, event=event)
                for event_index, event in enumerate(voice.events)
            )


def _ends_at(place: _EventPlace) -> _EventEnds:
    """The ends written at one event, each once; a chord stands by its first note."""
    kinds = dict.fromkeys(
        spanner_end.kind
        for spanner_end in place.measure.spanner_ends
        if _is_written_at(spanner_end=spanner_end, place=place)
    )
    first_note = notes_and_rests_of_event(place.event)[0]
    return _EventEnds(element_id=first_note.element_id, kinds=tuple(kinds))


def _is_written_at(*, spanner_end: SpannerEnd, place: _EventPlace) -> bool:
    is_on_voice = spanner_end.voice_number == place.voice.voice_number
    return is_on_voice and spanner_end.event_index == place.event_index


def _close_and_open(*, open_ends: _OpenEnds, event_ends: _EventEnds) -> list[Spanner]:
    """First close what is open, then open what starts here.

    A hairpin end that closed nothing closes a hairpin that starts on this same note.
    """
    element_id = event_ends.element_id
    has_slur_end = SpannerEndKind.SLUR_END in event_ends.kinds
    closed_slurs = open_ends.close_slur(element_id) if has_slur_end else []
    has_hairpin_end = SpannerEndKind.HAIRPIN_END in event_ends.kinds
    closed_hairpins = open_ends.close_hairpin(element_id) if has_hairpin_end else []
    open_ends.open_starts(event_ends)
    is_hairpin_end_waiting = has_hairpin_end and not closed_hairpins
    if is_hairpin_end_waiting:
        closed_hairpins = _close_hairpin_on_this_note(open_ends=open_ends, element_id=element_id)
    return [*closed_slurs, *closed_hairpins]


def _close_hairpin_on_this_note(*, open_ends: _OpenEnds, element_id: ElementId) -> list[Spanner]:
    """A hairpin that starts and ends on one note; without one the end has no partner."""
    closed_hairpins = open_ends.close_hairpin(element_id)
    if not closed_hairpins:
        open_ends.miss_start(element_id=element_id, kind=SpannerEndKind.HAIRPIN_END)
    return closed_hairpins

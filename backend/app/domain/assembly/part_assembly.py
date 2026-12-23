"""Page assembly: join the measures one part has on each page into one `Part`.

`app.domain.assembly.voice_assembly` does this for every part of a sheet and builds the `Score`.

It lives next to the page types rather than in `score/`, because it knows both levels; the
score model never imports page types.

Pure domain code without I/O. Assembly only places the measures; it never decides between
pages that disagree (for example two different printed key signatures). Rule checks report
such conflicts.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import assert_never

from app.domain.assembly.spanner_pairing import pair_spanner_ends
from app.domain.score.element_id import ElementId
from app.domain.score.events import Chord, Event, Note, Rest
from app.domain.score.instrument import Instrument
from app.domain.score.measure import FIRST_MEASURE_INDEX, Measure, Voice
from app.domain.score.score import Part
from app.domain.score.transposition import Transposition
from app.domain.score.voice_type import VoiceLineType, VoiceType
from app.domain.sheet.pages import FailedPage, PageMeasure, TranscribedPage
from app.domain.validation import InvalidDomainValueError, require_unique


class NoMeasuresToAssembleError(InvalidDomainValueError):
    """No transcribed page holds a measure, so there is no `Score` to build.

    A precondition error: the worker checks for "all pages failed" and "no music found" before
    it calls assembly, so this only fires on a caller bug.
    """


@dataclass(frozen=True, slots=True, kw_only=True)
class PartIdentity:
    """A part's id and name.

    Part assignment gives one per part.

    Attributes:
        element_id: The part's id, the one `app.domain.assembly.voice_assembly` puts into the part's
            element ids, e.g. `P1`.
        name: The part name shown to the user and written to exports.
        instrument: The instrument that plays the part, if known.
        transposition: How the instrument transposes, if it does.
        voice_type: The choir voice that sings the part, if known.
        voice_line_types: Who sings each voice line of a part shared by two singers.
        shares_staff_with: The other part on the same staff, for a split shared staff.
    """

    element_id: ElementId
    name: str
    instrument: Instrument | None = None
    transposition: Transposition | None = None
    voice_type: VoiceType | None = None
    voice_line_types: tuple[VoiceLineType, ...] = ()
    shares_staff_with: ElementId | None = None


def assemble_part_from_pages(
    *,
    pages: Sequence[TranscribedPage | FailedPage],
    part_identity: PartIdentity,
) -> Part:
    """Join the measures that one part has on each page into a `Part`.

    Steps:
        1. Reject pages that share a page number.
        2. Keep the transcribed pages, ordered by page number. Failed pages are skipped; the
           caller reports them as page issues.
        3. Drop ties that lead into a failed page (see below).
        4. Give every measure its running index across the kept pages.
        5. Pair the ends of slurs and hairpins, also across pages (`spanner_pairing`).
        6. Build the part.

    Signatures are copied only where printed. `tied_to_next` is copied as read, except when
    the page directly after is a failed page: then the last event of each voice line on the
    page loses its tie, because the tie's target is unknown. A page retry assembles again from
    the stored pages, so the tie comes back once the gap is filled. "Directly after" means
    the next page number; `pages` is expected to hold every page of the sheet.

    The part id is taken as given: `app.domain.assembly.voice_assembly` is responsible for building
    measure and event ids from the same part id.

    Args:
        pages: Every page of the sheet, in any order: the part's measures on it, or failed.
        part_identity: The id and name of the part the measures belong to.

    Returns:
        The part with its measures in reading order.

    Raises:
        InvalidDomainValueError: If two pages have the same page number, the part id is
            malformed, or an element id occurs on more than one page.
        NoMeasuresToAssembleError: If the transcribed pages hold no measure at all.
    """
    _require_unique_page_numbers(pages)
    transcribed_pages = _transcribed_pages_in_page_order(pages)
    pages_without_ties_into_gaps = _pages_without_ties_into_failed_pages(
        transcribed_pages=transcribed_pages, failed_page_numbers=_failed_page_numbers(pages)
    )
    page_measures = _page_measures_in_reading_order(pages_without_ties_into_gaps)
    if len(page_measures) == 0:
        message = "no transcribed page holds a measure"
        raise NoMeasuresToAssembleError(message)
    measures = _measures_with_running_index(page_measures)
    paired_ends = pair_spanner_ends(pages_without_ties_into_gaps)
    return Part(
        element_id=part_identity.element_id,
        name=part_identity.name,
        instrument=part_identity.instrument,
        transposition=part_identity.transposition,
        voice_type=part_identity.voice_type,
        voice_line_types=part_identity.voice_line_types,
        shares_staff_with=part_identity.shares_staff_with,
        measures=measures,
        spanners=paired_ends.spanners,
        unpaired_spanner_ends=paired_ends.unpaired_ends,
    )


def _require_unique_page_numbers(pages: Sequence[TranscribedPage | FailedPage]) -> None:
    page_numbers = [page.page_number for page in pages]
    require_unique(field_name="page numbers", values=page_numbers)


def _transcribed_pages_in_page_order(
    pages: Sequence[TranscribedPage | FailedPage],
) -> list[TranscribedPage]:
    transcribed_pages = [page for page in pages if isinstance(page, TranscribedPage)]
    return sorted(transcribed_pages, key=_page_number_of)


def _page_number_of(page: TranscribedPage) -> int:
    return page.page_number


def _failed_page_numbers(pages: Sequence[TranscribedPage | FailedPage]) -> frozenset[int]:
    return frozenset(page.page_number for page in pages if isinstance(page, FailedPage))


def _pages_without_ties_into_failed_pages(
    *, transcribed_pages: list[TranscribedPage], failed_page_numbers: frozenset[int]
) -> list[TranscribedPage]:
    checked_pages: list[TranscribedPage] = []
    for page in transcribed_pages:
        next_page_number = page.page_number + 1
        if next_page_number in failed_page_numbers:
            checked_pages.append(_page_without_ties_at_its_end(page))
        else:
            checked_pages.append(page)
    return checked_pages


def _page_without_ties_at_its_end(page: TranscribedPage) -> TranscribedPage:
    """Drop the tie on the last event of each voice line on the page.

    A voice line need not have events in the page's last measure, so the measures are walked
    from the end and each voice number is handled at the first voice with events.
    """
    handled_voice_numbers: set[int] = set()
    measures_from_the_end: list[PageMeasure] = []
    for measure in reversed(page.measures):
        checked_measure = _measure_without_ties_on_unhandled_voice_lines(
            measure=measure, handled_voice_numbers=handled_voice_numbers
        )
        measures_from_the_end.append(checked_measure)
    measures = tuple(reversed(measures_from_the_end))
    return replace(page, measures=measures)


def _measure_without_ties_on_unhandled_voice_lines(
    *, measure: PageMeasure, handled_voice_numbers: set[int]
) -> PageMeasure:
    """Drop the last tie of each voice with events whose line is not handled yet.

    Adds those voice numbers to `handled_voice_numbers`. Returns the measure unchanged when no
    voice needs a change.
    """
    voices: list[Voice] = []
    for voice in measure.voices:
        is_handled = voice.voice_number in handled_voice_numbers
        if is_handled or len(voice.events) == 0:
            voices.append(voice)
        else:
            handled_voice_numbers.add(voice.voice_number)
            voices.append(_voice_without_tie_on_last_event(voice))
    checked_voices = tuple(voices)
    if checked_voices == measure.voices:
        return measure
    return replace(measure, voices=checked_voices)


def _voice_without_tie_on_last_event(voice: Voice) -> Voice:
    last_event = _event_without_tie(voice.events[-1])
    events = (*voice.events[:-1], last_event)
    return replace(voice, events=events)


def _event_without_tie(event: Event) -> Event:
    match event:
        case Note():
            return replace(event, tied_to_next=False)
        case Rest():
            return event
        case Chord():
            notes = tuple(replace(note, tied_to_next=False) for note in event.notes)
            return Chord(notes=notes)
        case _:
            assert_never(event)


def _page_measures_in_reading_order(
    transcribed_pages: list[TranscribedPage],
) -> list[PageMeasure]:
    page_measures: list[PageMeasure] = []
    for page in transcribed_pages:
        page_measures.extend(page.measures)
    return page_measures


def _measures_with_running_index(page_measures: list[PageMeasure]) -> tuple[Measure, ...]:
    measures: list[Measure] = []
    for offset, page_measure in enumerate(page_measures):
        index = FIRST_MEASURE_INDEX + offset
        measure = _measure_from_page_measure(page_measure=page_measure, index=index)
        measures.append(measure)
    return tuple(measures)


def _measure_from_page_measure(*, page_measure: PageMeasure, index: int) -> Measure:
    return Measure(
        element_id=page_measure.element_id,
        index=index,
        printed_number=page_measure.printed_number,
        printed_time_signature=page_measure.printed_time_signature,
        printed_key_signature=page_measure.printed_key_signature,
        printed_clefs=page_measure.printed_clefs,
        voices=page_measure.voices,
        directions=page_measure.directions,
        repeat_marks=page_measure.repeat_marks,
        closing_bar_line=page_measure.closing_bar_line,
        jump_marks=page_measure.jump_marks,
        provenance=page_measure.provenance,
    )

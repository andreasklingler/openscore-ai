"""Page assembly: join the transcribed pages of one sheet into one `Score`.

It lives next to the page types rather than in `score/`, because it knows both levels; the
score model never imports page types.

Pure domain code without I/O. Assembly only places the measures; it never decides between
pages that disagree (for example two different printed key signatures). Rule checks report
such conflicts.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.pages import FailedPage, PageMeasure, TranscribedPage
from app.domain.score.element_id import ElementId
from app.domain.score.measure import FIRST_MEASURE_INDEX, Measure
from app.domain.score.score import Part, Score
from app.domain.validation import InvalidDomainValueError, require_unique


class NoMeasuresToAssembleError(InvalidDomainValueError):
    """No transcribed page holds a measure, so there is no `Score` to build.

    A precondition error: the worker checks for "all pages failed" and "no music found" before
    it calls assembly, so this only fires on a caller bug.
    """


@dataclass(frozen=True, slots=True, kw_only=True)
class PartIdentity:
    """The part that the assembled measures belong to.

    v1 reads one melody line per sheet, so a sheet becomes exactly one part.

    Attributes:
        element_id: The part's id, the same one the page conversion used for element ids,
            e.g. `P1`.
        name: The part name shown to the user and written to exports.
    """

    element_id: ElementId
    name: str


def assemble_score_from_pages(
    *,
    pages: Sequence[TranscribedPage | FailedPage],
    part_identity: PartIdentity,
) -> Score:
    """Join the transcribed pages of one sheet into a one-part `Score`.

    Steps:
        1. Reject pages that share a page number.
        2. Keep the transcribed pages, ordered by page number. Failed pages are skipped; the
           caller reports them as page issues.
        3. Give every measure its running index across the kept pages.
        4. Build the part and the score.

    Signatures are copied only where printed. `tied_to_next` is copied as read; assembly does
    not resolve ties. The part id is taken as given: the page conversion is responsible for
    building measure and event ids from the same part id.

    Args:
        pages: Every page of the sheet, transcribed or failed, in any order.
        part_identity: The id and name of the part the measures belong to.

    Returns:
        A score with one part and no title or composer.

    Raises:
        InvalidDomainValueError: If two pages have the same page number, the part id is
            malformed, or an element id occurs on more than one page.
        NoMeasuresToAssembleError: If the transcribed pages hold no measure at all.
    """
    _require_unique_page_numbers(pages)
    transcribed_pages = _transcribed_pages_in_page_order(pages)
    page_measures = _page_measures_in_reading_order(transcribed_pages)
    if len(page_measures) == 0:
        message = "no transcribed page holds a measure"
        raise NoMeasuresToAssembleError(message)
    measures = _measures_with_running_index(page_measures)
    part = Part(element_id=part_identity.element_id, name=part_identity.name, measures=measures)
    return Score(parts=(part,))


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
        provenance=page_measure.provenance,
    )

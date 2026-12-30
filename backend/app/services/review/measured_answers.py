"""Measure the note heads of the pages and hold the AI's answers against them."""

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from itertools import chain

from app.domain.review.ai_solving.measured import PageEvidence, resolutions_checked_against_page
from app.domain.review.ai_solving.proof import HarmonyProof
from app.domain.review.ai_solving.resolutions import Resolution
from app.domain.review.model.issues import ReviewIssue
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.model.events import Note
from app.domain.score.model.measure import notes_and_rests_of_measure
from app.domain.score.model.score import Score
from app.imaging.notes.note_head_check import NoteHeadCheckSettings, NoteHeadPositionLayer
from app.imaging.pixels.page_analysis import AnalyzedPage, analyzed_page_from_png
from app.imaging.pixels.page_pixels import UnreadablePageImageError

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoredPages:
    """The score the AI was asked about, with the PNG of each of its pages.

    Attributes:
        score: The score.
        page_images: The PNGs by page number. Left out of `repr`: sheet contents.
    """

    score: Score
    page_images: Mapping[int, bytes] = field(repr=False)


def checked_against_measured_pages(
    resolutions: tuple[Resolution, ...],
    pages: ScoredPages,
    settings: NoteHeadCheckSettings | None,
) -> tuple[Resolution, ...]:
    """The answers as they stand after measuring; with the check off, nothing is measured.

    Measuring takes a while, so call it in a worker thread.
    """
    evidence = PageEvidence(
        issues=_note_head_issues(pages=pages, settings=settings),
        read_notes=_read_notes(pages.score),
        other_parts=HarmonyProof(
            score=pages.score, edited_element_ids=frozenset(), locked_voice_ids=frozenset()
        ),
    )
    return resolutions_checked_against_page(resolutions=resolutions, evidence=evidence)


def _note_head_issues(
    *, pages: ScoredPages, settings: NoteHeadCheckSettings | None
) -> tuple[ReviewIssue, ...]:
    """A page whose image can't be read measures nothing."""
    if settings is None:
        return ()
    analyzed_pages: dict[int, AnalyzedPage] = {}
    for page_number, page_png in pages.page_images.items():
        try:
            analyzed_pages[page_number] = analyzed_page_from_png(page_png)
        except UnreadablePageImageError:
            logger.warning("Page %d not measured", page_number)
    layer = NoteHeadPositionLayer(settings=settings, pages=analyzed_pages)
    return layer.issues_of_score(pages.score)


def _read_notes(score: Score) -> dict[ElementId, NoteReading]:
    measures = chain.from_iterable(part.measures for part in score.parts)
    elements = chain.from_iterable(map(notes_and_rests_of_measure, measures))
    return {
        element.element_id: NoteReading(
            pitch=element.pitch, duration=element.duration, tied_to_next=element.tied_to_next
        )
        for element in elements
        if isinstance(element, Note)
    }

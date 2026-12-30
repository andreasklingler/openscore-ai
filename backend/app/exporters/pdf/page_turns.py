"""Choose where the pages of an engraved score break, so that a page can be turned at a rest.

The engraver first lays the music out on its own. Its systems are kept, and only the places
where a new page starts move to an earlier system that begins at a rest.
"""

import math
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from xml.etree import ElementTree

from app.domain.score.basics.element_id import ElementId

MINIMUM_PAGE_FILL = 0.6
"""A page is not left emptier than this to reach a rest."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PageLayout:
    """How the engraver laid the music out.

    Attributes:
        pages: For each page, the first measure id of each of its systems, top down.
    """

    pages: tuple[tuple[ElementId, ...], ...]


def layout_of_svg_pages(svg_pages: tuple[str, ...]) -> PageLayout:
    """Read which systems each drawn page holds; a system is known by its first measure."""
    pages: list[tuple[ElementId, ...]] = []
    for svg_page in svg_pages:
        # S314 warns about parsing untrusted XML. The engraver has just drawn this.
        root = ElementTree.fromstring(svg_page)  # noqa: S314
        first_measure_ids = [
            _first_measure_id(system)
            for system in root.iter()
            if "system" in system.get("class", "").split()
        ]
        pages.append(tuple(first_measure_ids))
    return PageLayout(pages=tuple(pages))


def _first_measure_id(system: ElementTree.Element) -> ElementId:
    measure = next(
        element for element in system.iter() if "measure" in element.get("class", "").split()
    )
    return ElementId(measure.attrib["id"])


def layout_with_calm_turns(*, layout: PageLayout, calm_ids: AbstractSet[ElementId]) -> PageLayout:
    """A page ends before a system that starts at a rest, unless that needs more pages.

    Args:
        layout: The engraver's own layout.
        calm_ids: The measures a new page may start with.

    Returns:
        The same systems, on as many pages.
    """
    systems = tuple(system for page in layout.pages for system in page)
    # The first page holds the title, so later pages take at least as many systems as it does.
    first_capacity = len(layout.pages[0])
    later_capacity = min((len(page) for page in layout.pages[1:-1]), default=first_capacity)
    pages: list[tuple[ElementId, ...]] = []
    page_start = 0
    for page_number in range(len(layout.pages)):
        capacity = first_capacity if page_number == 0 else later_capacity
        pages_after_this = len(layout.pages) - page_number - 1
        latest_end = min(page_start + capacity, len(systems))
        fullest_rest_of_pages = len(systems) - pages_after_this * later_capacity
        earliest_end = max(
            page_start + math.ceil(capacity * MINIMUM_PAGE_FILL), fullest_rest_of_pages
        )
        page_end = latest_end
        for end in range(latest_end, earliest_end - 1, -1):
            is_calm_end = end < len(systems) and systems[end] in calm_ids
            if is_calm_end:
                page_end = end
                break
        if pages_after_this == 0:
            page_end = len(systems)
        pages.append(systems[page_start:page_end])
        page_start = page_end
    return PageLayout(pages=tuple(pages))


def musicxml_with_breaks(*, musicxml: bytes, layout: PageLayout) -> bytes:
    """Write the layout's system and page breaks into the file, for the engraver to follow."""
    # S314 warns about parsing untrusted XML. These are the bytes we just wrote ourselves.
    root = ElementTree.fromstring(musicxml)  # noqa: S314
    top_part = next(root.iter("part"))
    measures_by_id = {measure.get("id"): measure for measure in top_part.iter("measure")}
    for page_index, page in enumerate(layout.pages):
        for system_index, measure_id in enumerate(page):
            is_first_of_score = page_index == 0 and system_index == 0
            if is_first_of_score:
                continue
            break_attribute = "new-page" if system_index == 0 else "new-system"
            print_element = ElementTree.Element("print", {break_attribute: "yes"})
            measures_by_id[measure_id].insert(0, print_element)
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)

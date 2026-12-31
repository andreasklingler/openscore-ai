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


@dataclass(frozen=True, slots=True, kw_only=True)
class _PageRoom:
    """Where a page starts and how many systems it and the pages after it take."""

    start: int
    capacity: int
    capacity_of_later_pages: int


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
    """A page ends early, before a system that starts at a rest, if no page gets too full.

    Args:
        layout: The engraver's own layout.
        calm_ids: The measures a new page may start with.

    Returns:
        The same systems on as many pages. Without a calm system, the layout as it was.
    """
    systems = tuple(system for page in layout.pages for system in page)
    capacities = _page_capacities(layout)
    pages: list[tuple[ElementId, ...]] = []
    page_start = 0
    for page_number, capacity in enumerate(capacities):
        room = _PageRoom(
            start=page_start,
            capacity=capacity,
            capacity_of_later_pages=sum(capacities[page_number + 1 :]),
        )
        page_end = _page_end(systems=systems, room=room, calm_ids=calm_ids)
        pages.append(systems[page_start:page_end])
        page_start = page_end
    return PageLayout(pages=tuple(pages))


def _page_capacities(layout: PageLayout) -> tuple[int, ...]:
    """How many systems each page takes: what the engraver put on it.

    The last page is often only partly used. It has room for as many systems as the emptiest
    page before it.
    """
    system_counts = tuple(len(page) for page in layout.pages)
    if len(system_counts) == 1:
        return system_counts
    # The first page holds the title, so it is not compared unless there is no other full page.
    full_page_counts = system_counts[1:-1] or system_counts[:1]
    last_capacity = max(system_counts[-1], min(full_page_counts))
    return (*system_counts[:-1], last_capacity)


def _page_end(
    *, systems: tuple[ElementId, ...], room: _PageRoom, calm_ids: AbstractSet[ElementId]
) -> int:
    """The index of the first system of the next page: the latest calm one, else a full page."""
    full_end = min(room.start + room.capacity, len(systems))
    earliest_filled_end = room.start + math.ceil(room.capacity * MINIMUM_PAGE_FILL)
    earliest_end_that_fits = len(systems) - room.capacity_of_later_pages
    earliest_end = max(earliest_filled_end, earliest_end_that_fits)
    for end in range(full_end, earliest_end - 1, -1):
        is_calm_end = end < len(systems) and systems[end] in calm_ids
        if is_calm_end:
            return end
    return full_end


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

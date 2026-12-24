"""Which systems of a page are asked for in one call, when a page is read system by system.

Every call gets the whole page, so it sees the clefs, key signatures and part labels of the
other systems and nothing is cut; only what it has to write down is limited, which is where the
time goes. Pure, without I/O.
"""

from dataclasses import dataclass

from app.domain.sheet.layout import (
    PageLayout,
    SystemLayout,
)

MINIMUM_SYSTEMS_TO_SPLIT = 2


@dataclass(frozen=True, slots=True, kw_only=True)
class SystemToRead:
    """One system of a page, counted from 1 at the top.

    Attributes:
        system_number: The system asked for.
        page_systems: All systems the layout found on the page, top to bottom.
    """

    system_number: int
    page_systems: tuple[SystemLayout, ...]

    @property
    def is_last(self) -> bool:
        """Whether no listed system follows; this call also reads any the layout missed."""
        return self.system_number == len(self.page_systems)


def systems_to_read(page_layout: PageLayout | None) -> tuple[SystemToRead, ...] | None:
    """List the page's systems to read one by one, or return None to read the page whole.

    The page is read whole when there is no layout or only one system, and when the systems do
    not all have the same number of staves, a sign that the layout is not reliable.
    """
    if page_layout is None or len(page_layout.systems) < MINIMUM_SYSTEMS_TO_SPLIT:
        return None
    if len(set(page_layout.staff_counts)) != 1:
        return None
    return tuple(
        SystemToRead(system_number=system.system_number, page_systems=page_layout.systems)
        for system in page_layout.systems
    )

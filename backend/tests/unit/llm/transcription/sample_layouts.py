"""Page layouts for tests of the layout hint, the prompt and the stored-result key."""

from app.domain.score.basics.provenance import (
    BoundingBox,
)
from app.domain.sheet.layout import (
    PageLayout,
    StaffLayout,
    SystemLayout,
)

STAFF_HEIGHT = 0.02
STAFF_DISTANCE = 0.04


def page_layout_with_staff_counts(*staff_counts: int, left_edge: float = 0.1) -> PageLayout:
    """A page with one system per staff count, its staves evenly spaced down the page."""
    systems: list[SystemLayout] = []
    staves_above = 0
    for system_number, staff_count in enumerate(staff_counts, start=1):
        staves = tuple(
            _staff(
                staff_number=staff_number,
                top_edge=(staves_above + staff_number) * STAFF_DISTANCE,
                left_edge=left_edge,
            )
            for staff_number in range(1, staff_count + 1)
        )
        systems.append(SystemLayout(system_number=system_number, staves=staves))
        staves_above += staff_count
    return PageLayout(systems=tuple(systems))


def _staff(*, staff_number: int, top_edge: float, left_edge: float) -> StaffLayout:
    box = BoundingBox(x0=left_edge, y0=top_edge, x1=0.9, y1=top_edge + STAFF_HEIGHT)
    return StaffLayout(staff_number=staff_number, box=box)

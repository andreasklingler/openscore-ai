"""Page layouts shared by the storage tests."""

from app.domain.score.basics.provenance import (
    BoundingBox,
)
from app.domain.sheet.layout import (
    BarLinePosition,
    PageLayout,
    StaffLayout,
    SystemLayout,
)


def smallest_page_layout_with_bar_line() -> PageLayout:
    """One system of one staff, closed by one bar line."""
    closing_bar_line = BarLinePosition(
        box=BoundingBox(x0=0.75, y0=0.25, x1=0.875, y1=0.5), is_joined_to_staff_below=False
    )
    staff = StaffLayout(
        staff_number=1,
        box=BoundingBox(x0=0.125, y0=0.25, x1=0.875, y1=0.5),
        bar_lines=(closing_bar_line,),
        ends_with_bar_line=True,
    )
    system = SystemLayout(system_number=1, staves=(staff,))
    return PageLayout(systems=(system,), bar_lines_were_searched=True)

"""Cut a page into one horizontal band per system, so each system can be read on its own.

A band is the full width of the page and reaches from the staff line that ends the system above
to the one that starts the system below (or to the page edge). Neighbouring bands overlap in the
whole gap between two systems, so words, dynamics and notes far above or below a system are in
the picture wherever they are written. Pure, without I/O.
"""

import itertools
from dataclasses import dataclass, replace

from app.domain.score.provenance import BoundingBox
from app.domain.sheet.layout import PageLayout, StaffLayout, SystemLayout

MINIMUM_SYSTEMS_TO_CUT = 2


@dataclass(frozen=True, slots=True, kw_only=True)
class SystemBand:
    """The part of a page that holds one system.

    Attributes:
        top: Where the band starts, as a fraction of the page height.
        bottom: Where the band ends, below `top`.
        layout: The band's one system, numbered 1, with positions relative to the band.
    """

    top: float
    bottom: float
    layout: PageLayout


def system_bands(page_layout: PageLayout | None) -> tuple[SystemBand, ...] | None:
    """Cut the page between its systems, or return None where that is not safe.

    The page is read whole when there is no layout or only one system, when the systems do not
    all have the same number of staves (a sign that staves were missed), or when two systems
    overlap.
    """
    if page_layout is None or len(page_layout.systems) < MINIMUM_SYSTEMS_TO_CUT:
        return None
    systems = page_layout.systems
    if len(set(page_layout.staff_counts)) != 1:
        return None
    if any(upper.box.y1 >= lower.box.y0 for upper, lower in itertools.pairwise(systems)):
        return None
    tops = [0.0, *(system.box.y1 for system in systems[:-1])]
    bottoms = [*(system.box.y0 for system in systems[1:]), 1.0]
    return tuple(
        SystemBand(
            top=top, bottom=bottom, layout=_band_layout(system=system, top=top, bottom=bottom)
        )
        for system, top, bottom in zip(systems, tops, bottoms, strict=True)
    )


def _band_layout(*, system: SystemLayout, top: float, bottom: float) -> PageLayout:
    staves = tuple(_band_staff(staff=staff, top=top, bottom=bottom) for staff in system.staves)
    band_system = SystemLayout(system_number=1, staves=staves, brace_groups=system.brace_groups)
    return PageLayout(systems=(band_system,))


def _band_staff(*, staff: StaffLayout, top: float, bottom: float) -> StaffLayout:
    """Place a staff relative to its band; bar lines are left out, the hint does not use them."""
    height = bottom - top
    box: BoundingBox = replace(
        staff.box,
        y0=max((staff.box.y0 - top) / height, 0.0),
        y1=min((staff.box.y1 - top) / height, 1.0),
    )
    return StaffLayout(staff_number=staff.staff_number, box=box)

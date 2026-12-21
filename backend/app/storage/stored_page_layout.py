"""The layout of a page as it is stored in the database: Pydantic models and conversions.

Inside the app a layout is the frozen dataclasses of `app.domain.layout`. In the database it is
the JSON of `StoredPageLayout` on the page's row, read back through Pydantic because data from
the database is boundary data. The JSON carries its own `format_version`, which follows the same
rules as the stored score's (see `app.storage.stored_score`).
"""

from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

from app.domain.layout import BarLinePosition, PageLayout, StaffLayout, SystemLayout
from app.storage.stored_score import StoredBoundingBox, StoredModel
from app.storage.stored_score_conversion import (
    bounding_box_from_stored_bounding_box,
    stored_bounding_box_from_bounding_box,
)

CURRENT_PAGE_LAYOUT_FORMAT_VERSION: Final = 1
"""The format that `stored_page_layout_from_page_layout` writes."""


class UnsupportedPageLayoutFormatError(ValueError):
    """Stored page layout JSON has a format version this code cannot read.

    A plain `ValueError`: it means a bug or a missing upgrade function, not a user error.
    """


class StoredBarLinePosition(StoredModel):
    """A stored `BarLinePosition`."""

    box: StoredBoundingBox
    is_joined_to_staff_below: bool


class StoredStaffLayout(StoredModel):
    """A stored `StaffLayout`."""

    staff_number: int
    box: StoredBoundingBox
    bar_lines: tuple[StoredBarLinePosition, ...]
    ends_with_bar_line: bool


class StoredSystemLayout(StoredModel):
    """A stored `SystemLayout`."""

    system_number: int
    staves: tuple[StoredStaffLayout, ...]


class StoredPageLayout(StoredModel):
    """A whole `PageLayout` as stored in `pages.page_layout_json`.

    Attributes:
        format_version: The stored format, always `CURRENT_PAGE_LAYOUT_FORMAT_VERSION` here.
        bar_lines_were_searched: Whether image analysis looked for bar lines, so a staff
            without any is known to have none.
        systems: The page's systems, top to bottom; empty when no staff was found.
    """

    format_version: Literal[1]  # change together with CURRENT_PAGE_LAYOUT_FORMAT_VERSION
    bar_lines_were_searched: bool
    systems: tuple[StoredSystemLayout, ...]


class _StoredPageLayoutFormat(BaseModel):
    """Only the format version of stored layout JSON, read before the rest of it."""

    model_config = ConfigDict(frozen=True, strict=True, extra="ignore")

    format_version: int


def stored_page_layout_from_json(json_text: str) -> StoredPageLayout:
    """Read stored page layout JSON, checking its format version first.

    Args:
        json_text: The JSON from `pages.page_layout_json`.

    Returns:
        The validated stored layout.

    Raises:
        UnsupportedPageLayoutFormatError: If the JSON has another format version.
        pydantic.ValidationError: If the JSON does not match `StoredPageLayout`.
    """
    stored_format = _StoredPageLayoutFormat.model_validate_json(json_text)
    if stored_format.format_version != CURRENT_PAGE_LAYOUT_FORMAT_VERSION:
        message = (
            f"stored page layout format {stored_format.format_version} is not supported, "
            f"expected {CURRENT_PAGE_LAYOUT_FORMAT_VERSION}"
        )
        raise UnsupportedPageLayoutFormatError(message)
    return StoredPageLayout.model_validate_json(json_text)


# From the domain layout to the stored layout


def stored_page_layout_from_page_layout(page_layout: PageLayout) -> StoredPageLayout:
    """Convert a domain `PageLayout` to the model that is stored as JSON."""
    stored_systems = tuple(_stored_system_from_system(system) for system in page_layout.systems)
    return StoredPageLayout(
        format_version=CURRENT_PAGE_LAYOUT_FORMAT_VERSION,
        bar_lines_were_searched=page_layout.bar_lines_were_searched,
        systems=stored_systems,
    )


def _stored_system_from_system(system: SystemLayout) -> StoredSystemLayout:
    stored_staves = tuple(_stored_staff_from_staff(staff) for staff in system.staves)
    return StoredSystemLayout(system_number=system.system_number, staves=stored_staves)


def _stored_staff_from_staff(staff: StaffLayout) -> StoredStaffLayout:
    stored_bar_lines = tuple(
        StoredBarLinePosition(
            box=stored_bounding_box_from_bounding_box(bar_line.box),
            is_joined_to_staff_below=bar_line.is_joined_to_staff_below,
        )
        for bar_line in staff.bar_lines
    )
    return StoredStaffLayout(
        staff_number=staff.staff_number,
        box=stored_bounding_box_from_bounding_box(staff.box),
        bar_lines=stored_bar_lines,
        ends_with_bar_line=staff.ends_with_bar_line,
    )


# From the stored layout back to the domain layout


def page_layout_from_stored_page_layout(stored_page_layout: StoredPageLayout) -> PageLayout:
    """Convert a stored layout back to the domain `PageLayout`.

    Raises:
        InvalidDomainValueError: If the stored layout breaks an invariant of the layout types.
    """
    systems = tuple(
        _system_from_stored_system(stored_system) for stored_system in stored_page_layout.systems
    )
    return PageLayout(
        systems=systems, bar_lines_were_searched=stored_page_layout.bar_lines_were_searched
    )


def _system_from_stored_system(stored_system: StoredSystemLayout) -> SystemLayout:
    staves = tuple(_staff_from_stored_staff(stored_staff) for stored_staff in stored_system.staves)
    return SystemLayout(system_number=stored_system.system_number, staves=staves)


def _staff_from_stored_staff(stored_staff: StoredStaffLayout) -> StaffLayout:
    bar_lines = tuple(
        BarLinePosition(
            box=bounding_box_from_stored_bounding_box(stored_bar_line.box),
            is_joined_to_staff_below=stored_bar_line.is_joined_to_staff_below,
        )
        for stored_bar_line in stored_staff.bar_lines
    )
    return StaffLayout(
        staff_number=stored_staff.staff_number,
        box=bounding_box_from_stored_bounding_box(stored_staff.box),
        bar_lines=bar_lines,
        ends_with_bar_line=stored_staff.ends_with_bar_line,
    )

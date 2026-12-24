import json

import pytest

from app.domain.sheet.layout import PageLayout
from app.imaging.layout.page_layout import page_layout_from_staves
from app.imaging.pixels.staff_lines import find_staves
from app.storage.formats.stored_page_layout import (
    UnsupportedPageLayoutFormatError,
    page_layout_from_stored_page_layout,
    stored_page_layout_from_json,
    stored_page_layout_from_page_layout,
)
from tests.support.sample_page_layouts import smallest_page_layout_with_bar_line
from tests.unit.imaging.synthetic_pages import (
    DrawnBarLine,
    DrawnStaff,
    blank_page,
    draw_bar_line,
    draw_staff,
    ink_of,
)

# The stored format of `smallest_page_layout_with_bar_line()`. If this test fails, the stored
# format changed: add the new field with a default, or raise
# CURRENT_PAGE_LAYOUT_FORMAT_VERSION and write an upgrade.
SMALLEST_LAYOUT_JSON: dict[str, object] = {
    "format_version": 2,
    "bar_lines_were_searched": True,
    "systems": [
        {
            "system_number": 1,
            "staves": [
                {
                    "staff_number": 1,
                    "box": {"x0": 0.125, "y0": 0.25, "x1": 0.875, "y1": 0.5},
                    "bar_lines": [
                        {
                            "box": {"x0": 0.75, "y0": 0.25, "x1": 0.875, "y1": 0.5},
                            "is_joined_to_staff_below": False,
                        }
                    ],
                    "ends_with_bar_line": True,
                }
            ],
            "brace_groups": [],
        }
    ],
}

# The same layout as format 1 stored it, before systems had brace groups. Never change it: pages
# stored in format 1 must stay readable.
SMALLEST_LAYOUT_FORMAT_1_JSON: dict[str, object] = {
    "format_version": 1,
    "bar_lines_were_searched": True,
    "systems": [
        {
            "system_number": 1,
            "staves": [
                {
                    "staff_number": 1,
                    "box": {"x0": 0.125, "y0": 0.25, "x1": 0.875, "y1": 0.5},
                    "bar_lines": [
                        {
                            "box": {"x0": 0.75, "y0": 0.25, "x1": 0.875, "y1": 0.5},
                            "is_joined_to_staff_below": False,
                        }
                    ],
                    "ends_with_bar_line": True,
                }
            ],
        }
    ],
}


def _page_layout_after_round_trip(page_layout: PageLayout) -> PageLayout:
    json_text = stored_page_layout_from_page_layout(page_layout).model_dump_json()
    return page_layout_from_stored_page_layout(stored_page_layout_from_json(json_text))


def _analyzed_layout_of_two_joined_staves() -> PageLayout:
    upper_staff = DrawnStaff(top_line_y=100)
    lower_staff = DrawnStaff(top_line_y=300)
    page = blank_page(width=1200, height=600)
    draw_staff(page=page, staff=upper_staff)
    draw_staff(page=page, staff=lower_staff)
    joining_bar_line = DrawnBarLine(x=600, upper_staff=upper_staff, lower_staff=lower_staff)
    draw_bar_line(page=page, bar_line=joining_bar_line)
    ink = ink_of(page)
    return page_layout_from_staves(ink=ink, staves=find_staves(ink))


def test_layout_found_by_image_analysis_survives_a_round_trip_through_json() -> None:
    page_layout = _analyzed_layout_of_two_joined_staves()
    upper_staff = page_layout.systems[0].staves[0]
    assert upper_staff.bar_lines[0].is_joined_to_staff_below

    assert _page_layout_after_round_trip(page_layout) == page_layout


def test_layout_stored_in_format_1_reads_back_without_brace_groups() -> None:
    stored_page_layout = stored_page_layout_from_json(json.dumps(SMALLEST_LAYOUT_FORMAT_1_JSON))

    page_layout = page_layout_from_stored_page_layout(stored_page_layout)

    assert page_layout == smallest_page_layout_with_bar_line()


def test_stored_layout_json_format_is_pinned() -> None:
    stored_page_layout = stored_page_layout_from_page_layout(smallest_page_layout_with_bar_line())

    assert json.loads(stored_page_layout.model_dump_json()) == SMALLEST_LAYOUT_JSON


def test_pinned_layout_json_reads_back_as_the_layout() -> None:
    stored_page_layout = stored_page_layout_from_json(json.dumps(SMALLEST_LAYOUT_JSON))

    page_layout = page_layout_from_stored_page_layout(stored_page_layout)

    assert page_layout == smallest_page_layout_with_bar_line()


def test_unknown_layout_format_version_is_rejected_before_the_rest_is_read() -> None:
    json_text = json.dumps({"format_version": 3, "something": "new"})

    with pytest.raises(UnsupportedPageLayoutFormatError, match="format 3"):
        stored_page_layout_from_json(json_text)

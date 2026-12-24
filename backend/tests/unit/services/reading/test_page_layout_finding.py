import logging

import pytest

from app.domain.sheet.page_images import (
    PageImage,
)
from app.services.reading.page_layout_finding import (
    find_page_layout,
)
from tests.unit.imaging.synthetic_pages import DrawnStaff, blank_page, draw_staff, png_of

NOT_A_PNG = b"secret melody"


def page_image(png_bytes: bytes) -> PageImage:
    return PageImage(page_number=3, png_bytes=png_bytes, width_pixels=1200, height_pixels=600)


def test_the_layout_holds_the_staves_of_the_page_image() -> None:
    page = blank_page()
    draw_staff(page=page, staff=DrawnStaff(top_line_y=100))

    page_layout = find_page_layout(page_image(png_of(page)))

    assert page_layout is not None
    assert page_layout.staff_counts == (1,)


def test_a_page_without_staves_has_a_layout_without_systems() -> None:
    page_layout = find_page_layout(page_image(png_of(blank_page())))

    assert page_layout is not None
    assert page_layout.systems == ()


def test_a_failed_analysis_gives_no_layout_and_logs_only_the_error_type(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.ERROR):
        page_layout = find_page_layout(page_image(NOT_A_PNG))

    assert page_layout is None
    assert "The layout of page 3 was not found: unexpected UnreadablePageImageError" in caplog.text
    assert "secret" not in caplog.text


def test_the_layout_is_found_on_the_usual_size_image_where_there_is_one() -> None:
    page_with_staff = blank_page()
    draw_staff(page=page_with_staff, staff=DrawnStaff(top_line_y=200))
    page_image = PageImage(
        page_number=1,
        png_bytes=png_of(blank_page()),
        width_pixels=1200,
        height_pixels=600,
        usual_size_png_bytes=png_of(page_with_staff),
    )

    layout = find_page_layout(page_image)

    assert layout is not None
    assert len(layout.systems) == 1

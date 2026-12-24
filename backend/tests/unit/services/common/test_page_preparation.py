import io

import pytest
from PIL import Image

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.uploads import (
    PdfPageTooLargeError,
    PdfUnreadableError,
)
from app.services.common.page_preparation import (
    count_pdf_pages,
    crop_white_margins,
    page_images_from_pdf,
)
from tests.support.sample_pdfs import (
    INK_BOX_HEIGHT_PIXELS,
    INK_BOX_WIDTH_PIXELS,
    PAGE_HEIGHT_PIXELS,
    PAGE_WIDTH_PIXELS,
    SAMPLE_PDF_DPI,
    blank_page,
    page_with_ink_box,
    pdf_from_pages,
    pdf_with_a_turned_scan,
    pdf_with_an_oversized_page,
    pdf_with_ink_pages,
    pdf_without_pages,
)

# Rendering at the DPI the sample PDFs were made with keeps pixel sizes easy to check.
SAMPLE_SETTINGS = AppSettings(page_render_dpi=SAMPLE_PDF_DPI)
NOT_A_PDF = b"Hello, this is plain text."


def test_count_pdf_pages_counts_every_page() -> None:
    pdf_bytes = pdf_with_ink_pages(page_count=3)

    assert count_pdf_pages(pdf_bytes=pdf_bytes, settings=SAMPLE_SETTINGS) == 3


def test_count_pdf_pages_rejects_bytes_that_are_not_a_pdf() -> None:
    with pytest.raises(PdfUnreadableError):
        count_pdf_pages(pdf_bytes=NOT_A_PDF, settings=SAMPLE_SETTINGS)


def test_count_pdf_pages_rejects_a_pdf_without_pages() -> None:
    with pytest.raises(PdfUnreadableError):
        count_pdf_pages(pdf_bytes=pdf_without_pages(), settings=SAMPLE_SETTINGS)


def test_page_images_are_numbered_from_one_in_page_order() -> None:
    pdf_bytes = pdf_with_ink_pages(page_count=2)

    page_images = page_images_from_pdf(pdf_bytes=pdf_bytes, settings=SAMPLE_SETTINGS)

    assert [page_image.page_number for page_image in page_images] == [1, 2]


def test_page_images_are_grayscale_pngs_cropped_to_the_ink() -> None:
    pdf_bytes = pdf_with_ink_pages(page_count=1)

    page_image = page_images_from_pdf(pdf_bytes=pdf_bytes, settings=SAMPLE_SETTINGS)[0]

    decoded_image = Image.open(io.BytesIO(page_image.png_bytes))
    assert decoded_image.format == "PNG"
    assert decoded_image.mode == "L"
    assert decoded_image.size == (INK_BOX_WIDTH_PIXELS, INK_BOX_HEIGHT_PIXELS)
    assert (page_image.width_pixels, page_image.height_pixels) == decoded_image.size


def test_page_resolution_follows_the_render_dpi_setting() -> None:
    # A blank page is not cropped, so its size shows the resolution alone.
    pdf_bytes = pdf_from_pages(pages=[blank_page()])
    double_resolution = AppSettings(page_render_dpi=2 * SAMPLE_PDF_DPI)

    page_image = page_images_from_pdf(pdf_bytes=pdf_bytes, settings=double_resolution)[0]

    assert page_image.width_pixels == 2 * PAGE_WIDTH_PIXELS
    assert page_image.height_pixels == 2 * PAGE_HEIGHT_PIXELS


def test_the_same_pdf_gives_the_same_image_bytes() -> None:
    # Image hashes are cache keys for stored AI results, so rendering must be repeatable.
    pdf_bytes = pdf_with_ink_pages(page_count=1)

    first_rendering = page_images_from_pdf(pdf_bytes=pdf_bytes, settings=SAMPLE_SETTINGS)
    second_rendering = page_images_from_pdf(pdf_bytes=pdf_bytes, settings=SAMPLE_SETTINGS)

    assert first_rendering == second_rendering


def test_a_blank_page_keeps_its_full_size() -> None:
    pdf_bytes = pdf_from_pages(pages=[page_with_ink_box(), blank_page()])

    page_images = page_images_from_pdf(pdf_bytes=pdf_bytes, settings=SAMPLE_SETTINGS)

    blank_page_image = page_images[1]
    assert blank_page_image.width_pixels == PAGE_WIDTH_PIXELS
    assert blank_page_image.height_pixels == PAGE_HEIGHT_PIXELS


def test_page_images_from_pdf_rejects_bytes_that_are_not_a_pdf() -> None:
    with pytest.raises(PdfUnreadableError):
        page_images_from_pdf(pdf_bytes=NOT_A_PDF, settings=SAMPLE_SETTINGS)


def test_crop_white_margins_ignores_light_scanner_noise() -> None:
    page = page_with_ink_box()
    page.putpixel(xy=(5, 5), value=230)

    cropped_page = crop_white_margins(page)

    assert cropped_page.size == (INK_BOX_WIDTH_PIXELS, INK_BOX_HEIGHT_PIXELS)


def test_count_pdf_pages_rejects_a_page_too_large_to_render() -> None:
    with pytest.raises(PdfPageTooLargeError, match="Page 1"):
        count_pdf_pages(pdf_bytes=pdf_with_an_oversized_page(), settings=SAMPLE_SETTINGS)


def test_page_images_from_pdf_rejects_a_page_too_large_to_render() -> None:
    with pytest.raises(PdfPageTooLargeError):
        page_images_from_pdf(pdf_bytes=pdf_with_an_oversized_page(), settings=SAMPLE_SETTINGS)


def test_the_page_size_limit_follows_its_setting() -> None:
    generous_settings = AppSettings(page_render_dpi=SAMPLE_PDF_DPI, max_page_side_inches=200)

    page_count = count_pdf_pages(pdf_bytes=pdf_with_an_oversized_page(), settings=generous_settings)

    assert page_count == 1


@pytest.mark.parametrize(
    ("full_size", "scan_dpi", "rendered_width"),
    [
        # Off: the configured 100 DPI, so a 300 DPI scan comes out at a third of its size.
        (False, 300, 133),
        # On: the scan's own resolution where it is higher.
        (True, 300, 400),
        # On, but the scan is coarser than the configured resolution: never rendered smaller.
        (True, 50, 800),
    ],
)
def test_full_size_images_follow_the_resolution_of_the_scan(
    *, full_size: bool, scan_dpi: int, rendered_width: int
) -> None:
    settings = AppSettings(page_render_dpi=SAMPLE_PDF_DPI, transcription_full_size_images=full_size)
    pdf_bytes = pdf_from_pages(pages=[page_with_ink_box()], dpi=scan_dpi)

    (page_image,) = page_images_from_pdf(pdf_bytes=pdf_bytes, settings=settings)

    assert page_image.width_pixels == pytest.approx(rendered_width, abs=2)


def test_a_scan_placed_a_quarter_turn_round_keeps_its_resolution() -> None:
    settings = AppSettings(page_render_dpi=SAMPLE_PDF_DPI, transcription_full_size_images=True)

    (page_image,) = page_images_from_pdf(
        pdf_bytes=pdf_with_a_turned_scan(scan_dpi=200), settings=settings
    )

    # A letter page, 8.5 inches wide, at the scan's 200 DPI.
    assert page_image.width_pixels == pytest.approx(1700, abs=2)


def test_a_page_rendered_larger_also_gets_a_usual_size_image_of_the_same_part() -> None:
    settings = AppSettings(page_render_dpi=SAMPLE_PDF_DPI, transcription_full_size_images=True)
    page = page_with_ink_box()
    # A single dark pixel in the margin, which a coarser rendering averages away.
    page.putpixel(xy=(40, 1000), value=0)

    (page_image,) = page_images_from_pdf(
        pdf_bytes=pdf_from_pages(pages=[page], dpi=300), settings=settings
    )

    assert page_image.usual_size_png_bytes is not None
    usual_image = Image.open(io.BytesIO(page_image.usual_size_png_bytes))
    assert usual_image.width / usual_image.height == pytest.approx(
        page_image.width_pixels / page_image.height_pixels, rel=0.01
    )


def test_a_page_of_the_usual_size_has_no_second_image() -> None:
    pdf_bytes = pdf_with_ink_pages(page_count=1)

    (page_image,) = page_images_from_pdf(pdf_bytes=pdf_bytes, settings=SAMPLE_SETTINGS)

    assert page_image.usual_size_png_bytes is None


def test_a_page_with_only_a_speck_of_ink_can_still_be_prepared() -> None:
    settings = AppSettings(page_render_dpi=SAMPLE_PDF_DPI, transcription_full_size_images=True)
    page = Image.new(mode="L", size=page_with_ink_box().size, color=255)
    page.putpixel(xy=(100, 100), value=0)

    (page_image,) = page_images_from_pdf(
        pdf_bytes=pdf_from_pages(pages=[page], dpi=300), settings=settings
    )

    assert page_image.usual_size_png_bytes is not None

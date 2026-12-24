import numpy as np
import pytest

from app.imaging.pixels.page_pixels import (
    UnreadablePageImageError,
    gray_pixels_from_png,
    ink_mask_from_gray_pixels,
    otsu_threshold,
)
from tests.unit.imaging.synthetic_pages import PEN, blank_page, png_of


def test_png_decodes_into_the_same_gray_pixels() -> None:
    page = blank_page(width=40, height=30)
    page[10:12, 5:35] = PEN

    pixels = gray_pixels_from_png(png_of(page))

    assert np.array_equal(pixels, page)


def test_bytes_that_are_not_an_image_are_unreadable() -> None:
    with pytest.raises(UnreadablePageImageError):
        gray_pixels_from_png(b"not a png")


def test_threshold_splits_faint_ink_from_grey_paper() -> None:
    page = np.full((20, 20), 200, dtype=np.uint8)
    page[5:8, :] = 120

    threshold = otsu_threshold(page)

    assert 120 < threshold <= 200
    ink = ink_mask_from_gray_pixels(page)
    assert ink[5:8].all()
    assert not ink[10:].any()

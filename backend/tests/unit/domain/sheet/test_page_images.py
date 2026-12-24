import pytest

from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.domain.sheet.page_images import (
    PageImage,
)


def test_page_image_keeps_its_page_number_and_size() -> None:
    page_image = PageImage(page_number=2, png_bytes=b"png", width_pixels=40, height_pixels=30)

    assert page_image.page_number == 2
    assert (page_image.width_pixels, page_image.height_pixels) == (40, 30)


def test_page_image_rejects_page_zero() -> None:
    with pytest.raises(InvalidDomainValueError, match="page_number"):
        PageImage(page_number=0, png_bytes=b"png", width_pixels=40, height_pixels=30)


def test_page_image_rejects_an_empty_width() -> None:
    with pytest.raises(InvalidDomainValueError, match="width_pixels"):
        PageImage(page_number=1, png_bytes=b"png", width_pixels=0, height_pixels=30)


def test_page_image_rejects_an_empty_height() -> None:
    with pytest.raises(InvalidDomainValueError, match="height_pixels"):
        PageImage(page_number=1, png_bytes=b"png", width_pixels=40, height_pixels=0)


def test_page_image_rejects_missing_image_bytes() -> None:
    with pytest.raises(InvalidDomainValueError, match="png_bytes"):
        PageImage(page_number=1, png_bytes=b"", width_pixels=40, height_pixels=30)

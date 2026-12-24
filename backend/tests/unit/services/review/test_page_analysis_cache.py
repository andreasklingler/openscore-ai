from pathlib import Path
from typing import override

import numpy as np
import pytest

from app.domain.jobs.content_hash import (
    ContentHash,
)
from app.imaging.pixels.page_pixels import (
    UnreadablePageImageError,
)
from app.services.review.page_analysis_cache import (
    PageAnalysisCache,
)
from app.storage.engine.file_store import (
    FileStore,
)
from tests.unit.imaging.synthetic_pages import DrawnStaff, blank_page, draw_staff, png_of


class CountingFileStore(FileStore):
    """A file store that counts how often a page image is loaded."""

    def __init__(self, *, data_directory: Path) -> None:
        super().__init__(data_directory=data_directory)
        self.load_count = 0

    @override
    def load_page_image(self, *, image_hash: ContentHash) -> bytes:
        self.load_count += 1
        return super().load_page_image(image_hash=image_hash)


def page_png(top_line_y: int) -> bytes:
    page = blank_page()
    draw_staff(page=page, staff=DrawnStaff(top_line_y=top_line_y))
    return png_of(page)


def test_page_is_analyzed_once_and_then_served_from_the_cache(tmp_path: Path) -> None:
    file_store = CountingFileStore(data_directory=tmp_path)
    image_hash = file_store.save_page_image(png_bytes=page_png(100))
    cache = PageAnalysisCache(file_store=file_store)

    first_page = cache.analyzed_page(image_hash)
    second_page = cache.analyzed_page(image_hash)

    assert file_store.load_count == 1
    assert len(first_page.staves) == 1
    assert second_page.staves == first_page.staves
    assert np.array_equal(second_page.ink, first_page.ink)


def test_least_recently_used_page_leaves_a_full_cache(tmp_path: Path) -> None:
    file_store = CountingFileStore(data_directory=tmp_path)
    first_hash = file_store.save_page_image(png_bytes=page_png(100))
    second_hash = file_store.save_page_image(png_bytes=page_png(200))
    cache = PageAnalysisCache(file_store=file_store, capacity=1)

    cache.analyzed_page(first_hash)
    cache.analyzed_page(second_hash)
    cache.analyzed_page(first_hash)

    assert file_store.load_count == 3


def test_unreadable_page_image_is_reported(tmp_path: Path) -> None:
    file_store = FileStore(data_directory=tmp_path)
    image_hash = file_store.save_page_image(png_bytes=b"not a png")
    cache = PageAnalysisCache(file_store=file_store)

    with pytest.raises(UnreadablePageImageError):
        cache.analyzed_page(image_hash)

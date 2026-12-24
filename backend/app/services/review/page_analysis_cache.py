"""Keeps analyzed page images in memory, so a review state does not scan every page again.

Page images never change for an image hash, so an entry never goes stale; the least recently
used page is dropped when the cache is full. Safe to use from several worker threads.
"""

import threading
from collections import OrderedDict

from app.domain.jobs.content_hash import (
    ContentHash,
)
from app.imaging.pixels.page_analysis import (
    AnalyzedPage,
    PackedAnalyzedPage,
    analyzed_page_from_png,
    packed_analyzed_page,
    unpacked_analyzed_page,
)
from app.storage.engine.file_store import (
    FileStore,
)

DEFAULT_CACHED_PAGE_COUNT = 64
"""Packed pages take well under a megabyte each at the default resolution."""


class PageAnalysisCache:
    """Analyzed page images by image hash, loaded from the file store when missing."""

    def __init__(self, *, file_store: FileStore, capacity: int = DEFAULT_CACHED_PAGE_COUNT) -> None:
        """Load page images from `file_store` and keep at most `capacity` analyzed pages."""
        self._file_store = file_store
        self._capacity = capacity
        self._pages: OrderedDict[ContentHash, PackedAnalyzedPage] = OrderedDict()
        self._lock = threading.Lock()

    def analyzed_page(self, image_hash: ContentHash) -> AnalyzedPage:
        """Return the analyzed page image, analyzing it first if it is not cached.

        Blocking: call it from a worker thread.

        Raises:
            StoredFileMissingError: If the file store has no image with this hash.
            UnreadablePageImageError: If the stored image cannot be decoded.
        """
        with self._lock:
            cached_page = self._pages.get(image_hash)
            if cached_page is not None:
                self._pages.move_to_end(image_hash)
                return unpacked_analyzed_page(cached_page)
        # Analyzed outside the lock, so other pages are served meanwhile. Two requests may
        # analyze the same new page at once; both get the same result, so that is harmless.
        png_bytes = self._file_store.load_page_image(image_hash=image_hash)
        analyzed_page = analyzed_page_from_png(png_bytes)
        with self._lock:
            self._pages[image_hash] = packed_analyzed_page(analyzed_page)
            self._pages.move_to_end(image_hash)
            while len(self._pages) > self._capacity:
                self._pages.popitem(last=False)
        return analyzed_page

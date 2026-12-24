"""Run the note head check on page images that are already in memory.

The review loads and caches its page analyses itself; the evaluation has the images at hand and
no file store.
"""

from dataclasses import dataclass

import anyio.to_thread

from app.domain.review.model.issues import (
    ReviewIssue,
)
from app.domain.score.model.score import (
    Score,
)
from app.imaging.notes.note_head_check import (
    NoteHeadCheckSettings,
    NoteHeadPositionLayer,
)
from app.imaging.pixels.page_analysis import (
    AnalyzedPage,
    analyzed_page_from_png,
)
from app.services.reading.sheet_transcription import (
    SheetPage,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class PageNoteHeadCheck:
    """The note head check of one sheet's page images."""

    settings: NoteHeadCheckSettings
    pages: tuple[SheetPage, ...]

    async def run(self, score: Score) -> tuple[ReviewIssue, ...]:
        """Analyze every page in a worker thread, then measure the notes of `score`."""
        analyzed_pages = await anyio.to_thread.run_sync(self._analyzed_pages)
        note_head_layer = NoteHeadPositionLayer(settings=self.settings, pages=analyzed_pages)
        return await note_head_layer.run(score)

    def _analyzed_pages(self) -> dict[int, AnalyzedPage]:
        return {page.page_number: analyzed_page_from_png(page.png_bytes) for page in self.pages}

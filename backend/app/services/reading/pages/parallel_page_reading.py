"""Reading several pages of one sheet at once: who may read when, and what ends the reading.

Knows nothing about AI calls or storage; `app.services.reading.transcription.sheet_transcription`
decides what reading a page means. Everything runs on one event loop, so the token budget, the
progress
listener and the database sessions, none of which wait for the event loop, never interleave.
"""

import asyncio
from collections import defaultdict
from collections.abc import AsyncGenerator, Coroutine, Sequence
from contextlib import asynccontextmanager

from app.domain.jobs.content_hash import ContentHash


class PageReadingTurns:
    """Hands out turns to read a page: a limited number at once, and one at a time per image."""

    def __init__(self, *, parallel_pages: int) -> None:
        """Allow `parallel_pages` pages to be read at once."""
        self._free_places = asyncio.Semaphore(parallel_pages)
        self._lock_by_image: defaultdict[ContentHash, asyncio.Lock] = defaultdict(asyncio.Lock)

    @asynccontextmanager
    async def turn_for_image(self, image_hash: ContentHash) -> AsyncGenerator[None]:
        """Wait for a turn to read the page with this image, and hold it inside the `with`.

        A page whose image equals that of a page being read waits until that page is done, so
        it finds the stored result instead of paying for the same call. It waits for the image
        first, so it takes no place from other pages meanwhile.
        """
        async with self._lock_by_image[image_hash], self._free_places:
            yield


async def results_of_parallel_readings[PageResult](
    readings: Sequence[Coroutine[None, None, PageResult]],
) -> tuple[PageResult, ...]:
    """Run the readings together and return their results in the order given.

    If a reading raises, the others are cancelled and that error is raised as it is, not
    wrapped in an `ExceptionGroup`, so callers handle and log the real error type. A reading
    that waited for the failed one's place may still start just before it is cancelled.
    """
    try:
        async with asyncio.TaskGroup() as task_group:
            reading_tasks = [task_group.create_task(reading) for reading in readings]
    except ExceptionGroup as error_group:
        first_error = error_group.exceptions[0]
        # Only the first error is reported: any other came while the sheet was already ending.
        # `from None`: the group would only repeat the error.
        raise first_error from None
    return tuple(task.result() for task in reading_tasks)

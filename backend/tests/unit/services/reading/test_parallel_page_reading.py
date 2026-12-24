import asyncio

import pytest

from app.domain.jobs.content_hash import (
    content_hash_of_bytes,
)
from app.services.reading.parallel_page_reading import (
    PageReadingTurns,
    results_of_parallel_readings,
)

pytestmark = pytest.mark.anyio

TEST_TIMEOUT_SECONDS = 5


@pytest.fixture
def anyio_backend() -> str:
    # The code uses asyncio's own locks and task groups, as the worker does.
    return "asyncio"


async def test_results_come_back_in_the_order_given_even_if_a_later_reading_ends_first() -> None:
    second_has_ended = asyncio.Event()

    async def first_reading() -> str:
        await second_has_ended.wait()
        return "first"

    async def second_reading() -> str:
        second_has_ended.set()
        return "second"

    async with asyncio.timeout(TEST_TIMEOUT_SECONDS):
        results = await results_of_parallel_readings([first_reading(), second_reading()])

    assert results == ("first", "second")


async def test_an_error_cancels_the_other_readings_and_is_raised_unwrapped() -> None:
    cancelled_readings: list[str] = []

    async def endless_reading() -> None:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled_readings.append("endless")
            raise

    async def broken_reading() -> None:
        message = "broken"
        raise OSError(message)

    async with asyncio.timeout(TEST_TIMEOUT_SECONDS):
        with pytest.raises(OSError, match="broken"):
            await results_of_parallel_readings([endless_reading(), broken_reading()])

    assert cancelled_readings == ["endless"]


async def test_a_page_waiting_for_its_image_takes_no_place_from_other_pages() -> None:
    turns = PageReadingTurns(parallel_pages=2)
    same_image = content_hash_of_bytes(b"same image")
    other_image = content_hash_of_bytes(b"other image")
    other_page_was_read = asyncio.Event()
    turns_taken: list[str] = []

    async def read_first_page() -> None:
        async with turns.turn_for_image(same_image):
            turns_taken.append("first")
            # Ends only if the page with the other image gets the second place.
            await other_page_was_read.wait()

    async def read_page_with_the_same_image() -> None:
        async with turns.turn_for_image(same_image):
            turns_taken.append("same image")

    async def read_page_with_another_image() -> None:
        async with turns.turn_for_image(other_image):
            turns_taken.append("other image")
            other_page_was_read.set()

    async with asyncio.timeout(TEST_TIMEOUT_SECONDS):
        await results_of_parallel_readings(
            [read_first_page(), read_page_with_the_same_image(), read_page_with_another_image()]
        )

    assert turns_taken == ["first", "other image", "same image"]

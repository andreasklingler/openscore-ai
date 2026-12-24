"""The transcription service reads several pages of a sheet at once, within its limits."""

import asyncio
from collections.abc import Iterator
from dataclasses import dataclass, field
from uuid import UUID

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.job import (
    JobId,
    PageFailureReason,
)
from app.domain.sheet.pages import (
    FailedPage,
)
from app.llm.calls.client import (
    LlmProvider,
    LlmRequest,
    LlmResponse,
)
from app.llm.calls.sheet_budget import (
    InMemorySheetBudget,
)
from app.llm.transcription.notes.settings import (
    TranscriptionSettings,
)
from app.services.reading.sheet_arrangement import (
    ReadSheetPage,
)
from app.services.reading.sheet_transcription import (
    SheetPage,
    SheetTranscriptionRequest,
    SheetTranscriptionService,
)
from app.storage.engine.database import (
    create_database_engine,
    create_session_factory,
)
from tests.support.overlapping_llm_client import OverlappingLlmClient
from tests.support.scripted_llm_client import SCRIPTED_TOKENS_PER_CALL, one_note_page_response

pytestmark = pytest.mark.anyio

SETTINGS = TranscriptionSettings(
    model="gpt-test",
    temperature=0,
    max_output_tokens=4000,
    timeout_seconds=60,
    max_attempts=1,
    retry_base_delay_seconds=0,
)
PARALLEL_PAGES = 3
TEST_TIMEOUT_SECONDS = 5


@pytest.fixture
def anyio_backend() -> str:
    # The worker runs the service on asyncio, so the tests do too.
    return "asyncio"


@pytest.fixture
def session_factory(app_settings: AppSettings) -> Iterator[sessionmaker[Session]]:
    engine = create_database_engine(app_settings.database_url)
    yield create_session_factory(engine)
    engine.dispose()


@dataclass(kw_only=True)
class RecordingProgress:
    events: list[str] = field(default_factory=list[str])

    def page_started(self, *, page_number: int) -> None:
        self.events.append(f"started {page_number}")

    def page_finished(self, *, page: ReadSheetPage | FailedPage) -> None:
        self.events.append(f"finished {page.page_number}")


def sheet_request(
    *, image_texts: list[str], token_limit: int = 100_000, progress: RecordingProgress | None = None
) -> SheetTranscriptionRequest:
    pages = tuple(
        SheetPage(page_number=page_number, png_bytes=image_text.encode(), page_layout=None)
        for page_number, image_text in enumerate(image_texts, start=1)
    )
    return SheetTranscriptionRequest(
        job_id=JobId(UUID("12345678-1234-5678-1234-567812345678")),
        pages=pages,
        settings=SETTINGS,
        budget=InMemorySheetBudget(token_limit=token_limit, tokens_already_used=0),
        progress=progress if progress is not None else RecordingProgress(),
        parallel_pages=PARALLEL_PAGES,
    )


async def test_no_more_than_the_parallel_pages_are_read_at_once_and_their_order_is_kept(
    session_factory: sessionmaker[Session],
) -> None:
    client = OverlappingLlmClient()
    service = SheetTranscriptionService(client=client, session_factory=session_factory)
    request = sheet_request(image_texts=["a", "b", "c", "d", "e"])

    result = await service.transcribe_sheet_pages(request=request)

    assert client.most_calls_at_once == PARALLEL_PAGES
    assert [page.page_number for page in result.pages] == [1, 2, 3, 4, 5]
    assert result.tokens_used == 5 * SCRIPTED_TOKENS_PER_CALL


async def test_a_page_is_reported_as_started_only_when_its_turn_comes(
    session_factory: sessionmaker[Session],
) -> None:
    service = SheetTranscriptionService(
        client=OverlappingLlmClient(), session_factory=session_factory
    )
    progress = RecordingProgress()

    await service.transcribe_sheet_pages(
        request=sheet_request(image_texts=["a", "b", "c", "d"], progress=progress)
    )

    assert progress.events[:4] == ["started 1", "started 2", "started 3", "finished 1"]
    assert sorted(progress.events[4:]) == ["finished 2", "finished 3", "finished 4", "started 4"]


async def test_pages_with_the_same_image_are_paid_for_once(
    session_factory: sessionmaker[Session],
) -> None:
    client = OverlappingLlmClient()
    service = SheetTranscriptionService(client=client, session_factory=session_factory)

    result = await service.transcribe_sheet_pages(
        request=sheet_request(image_texts=["same", "same", "other"])
    )

    assert len(client.requests) == 2
    assert all(isinstance(page, ReadSheetPage) for page in result.pages)


async def test_the_budget_is_exceeded_by_no_more_than_the_calls_already_running(
    session_factory: sessionmaker[Session],
) -> None:
    client = OverlappingLlmClient()
    service = SheetTranscriptionService(client=client, session_factory=session_factory)
    request = sheet_request(
        image_texts=["a", "b", "c", "d", "e"], token_limit=SCRIPTED_TOKENS_PER_CALL
    )

    result = await service.transcribe_sheet_pages(request=request)

    assert len(client.requests) == PARALLEL_PAGES
    assert result.pages[3:] == (
        FailedPage(page_number=4, reason=PageFailureReason.BUDGET_EXCEEDED),
        FailedPage(page_number=5, reason=PageFailureReason.BUDGET_EXCEEDED),
    )


@dataclass(kw_only=True)
class ClientThatBreaksOnOnePage:
    """Answers the image "answered", breaks on "broken" and never answers any other image."""

    cancelled_images: list[bytes] = field(default_factory=list[bytes])

    @property
    def provider(self) -> LlmProvider:
        return LlmProvider.OPENAI

    async def complete(self, *, request: LlmRequest) -> LlmResponse:
        image = request.page_image.data
        if image == b"answered":
            return one_note_page_response()
        if image == b"broken":
            message = "not a page reading error"
            raise OSError(message)
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            self.cancelled_images.append(image)
            raise
        return one_note_page_response()


async def test_an_unexpected_error_ends_the_sheet_but_keeps_the_answers_already_received(
    session_factory: sessionmaker[Session],
) -> None:
    breaking_client = ClientThatBreaksOnOnePage()
    breaking_service = SheetTranscriptionService(
        client=breaking_client, session_factory=session_factory
    )

    async with asyncio.timeout(TEST_TIMEOUT_SECONDS):
        with pytest.raises(OSError, match="not a page reading error"):
            await breaking_service.transcribe_sheet_pages(
                request=sheet_request(image_texts=["answered", "endless", "broken"])
            )

    assert breaking_client.cancelled_images == [b"endless"]
    second_client = OverlappingLlmClient()
    second_service = SheetTranscriptionService(
        client=second_client, session_factory=session_factory
    )
    await second_service.transcribe_sheet_pages(request=sheet_request(image_texts=["answered"]))
    assert second_client.requests == []

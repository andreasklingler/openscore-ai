import json
import logging
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings
from app.domain.jobs.content_hash import content_hash_of_bytes
from app.domain.jobs.job import JobId, PageFailureReason
from app.domain.parts.model.part_assignment import SurveyNotice
from app.domain.score.basics.provenance import BoundingBox
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.directions import DynamicMark
from app.domain.score.model.events import notes_of_event
from app.domain.sheet.layout import PageLayout, StaffLayout, SystemLayout
from app.domain.sheet.pages import FailedPage, MultiStaffPage, PageMeasure, PageMetadata
from app.domain.sheet.reading_choice import PerformerChoice, ReadingChoice, ReadingStaffChoice
from app.llm.calls.call_provenance import LlmCallProvenance
from app.llm.calls.client import LlmProvider, LlmResponse
from app.llm.calls.errors import LlmRefusalError
from app.llm.calls.sheet_budget import InMemorySheetBudget
from app.llm.transcription.notes.settings import TranscriptionSettings
from app.llm.transcription.notes.stage import StoredTranscription
from app.llm.transcription.notes.stored_results import (
    PageImageWithLayout,
    multi_staff_cache_key,
    transcription_record_from_result,
)
from app.llm.transcription.notes.voiced_request import VOICED_PROMPT_VERSION
from app.llm.transcription.schemas.output_schema import BoundingBoxOutput
from app.llm.transcription.schemas.voiced_output_schema import (
    VOICED_SCHEMA_VERSION,
    VoicedPageOutput,
)
from app.services.reading.arrangement.sheet_arrangement import (
    ReadSheetPage,
    SheetKnowledge,
    converted_pages,
    part_assignment_for_pages,
    score_from_read_pages,
)
from app.services.reading.transcription.sheet_transcription import SheetTranscriptionService
from app.services.reading.transcription.transcription_types import (
    SheetPage,
    SheetReadability,
    SheetTranscriptionRequest,
    SheetTranscriptionResult,
    StoredPageImage,
    StoredTranscriptionMissingError,
    sheet_readability_of_pages,
)
from app.storage.engine.database import create_database_engine, create_session_factory
from app.storage.engine.tables import StoredTranscriptionRow
from app.storage.repositories.stored_transcription_repository import StoredTranscriptionRepository
from tests.support.scripted_llm_client import (
    SCRIPTED_TOKENS_PER_CALL,
    SCRIPTED_USAGE,
    ScriptedLlmClient,
    one_note_page_response,
)
from tests.unit.llm.survey.sample_outputs import JsonObject
from tests.unit.llm.transcription.sample_layouts import page_layout_with_staff_counts
from tests.unit.llm.transcription.sample_marked_outputs import sample_signs_output
from tests.unit.llm.transcription.sample_voiced_outputs import (
    sample_one_note_voiced_page,
    sample_voiced_page_output,
    validated_voiced,
)

pytestmark = pytest.mark.anyio

JOB_ID = JobId(UUID("12345678-1234-5678-1234-567812345678"))
SHEET_CONTENT = "secret melody"
SETTINGS = TranscriptionSettings(
    model="gpt-test",
    temperature=0,
    max_output_tokens=4000,
    timeout_seconds=60,
    max_attempts=1,
    retry_base_delay_seconds=0,
)


@pytest.fixture
def anyio_backend() -> str:
    # The worker runs the service on asyncio, so the tests do too.
    return "asyncio"


@pytest.fixture
def session_factory(app_settings: AppSettings) -> Iterator[sessionmaker[Session]]:
    engine = create_database_engine(app_settings.database_url)
    yield create_session_factory(engine)
    engine.dispose()


def sheet_page(
    *, page_number: int, image_text: str | None = None, page_layout: PageLayout | None = None
) -> SheetPage:
    # Different bytes give a different image hash, so each page has its own cache key.
    image = image_text if image_text is not None else f"page {page_number}"
    return SheetPage(page_number=page_number, png_bytes=image.encode(), page_layout=page_layout)


def readability_of(result: SheetTranscriptionResult) -> SheetReadability:
    return sheet_readability_of_pages(converted_pages(result.pages))


def sheet_request(
    *, pages: tuple[SheetPage, ...], budget: InMemorySheetBudget | None = None
) -> SheetTranscriptionRequest:
    sheet_budget = budget if budget is not None else roomy_budget()
    return SheetTranscriptionRequest(
        job_id=JOB_ID, pages=pages, settings=SETTINGS, budget=sheet_budget
    )


def roomy_budget() -> InMemorySheetBudget:
    return InMemorySheetBudget(token_limit=100_000, tokens_already_used=0)


def refusal() -> LlmRefusalError:
    return LlmRefusalError(message=f"refused to read {SHEET_CONTENT}", usage=SCRIPTED_USAGE)


def first_measure_of(page: MultiStaffPage) -> PageMeasure:
    return page.systems[0].staves[0].measures[0]


def stored_image_of(page: SheetPage) -> StoredPageImage:
    return StoredPageImage(
        page_number=page.page_number,
        image_hash=content_hash_of_bytes(page.png_bytes),
        page_layout=page.page_layout,
    )


def stored_transcription_count(session_factory: sessionmaker[Session]) -> int:
    with session_factory() as session:
        return session.scalar(select(func.count()).select_from(StoredTranscriptionRow)) or 0


async def test_every_page_is_read_converted_and_counted(
    session_factory: sessionmaker[Session],
) -> None:
    client = ScriptedLlmClient()
    service = SheetTranscriptionService(client=client, session_factory=session_factory)
    request = sheet_request(pages=(sheet_page(page_number=1), sheet_page(page_number=2)))

    result = await service.transcribe_sheet_pages(request=request)

    assert [page.page_number for page in result.pages] == [1, 2]
    first_page = converted_pages(result.pages)[0]
    assert isinstance(first_page, MultiStaffPage)
    assert str(first_measure_of(first_page).element_id) == "P1-pg1-m1"
    assert readability_of(result) is SheetReadability.READABLE
    assert result.tokens_used == 2 * SCRIPTED_TOKENS_PER_CALL
    assert len(client.requests) == 2


async def test_new_results_are_stored_and_reused_without_a_call(
    session_factory: sessionmaker[Session],
) -> None:
    pages = (sheet_page(page_number=1), sheet_page(page_number=2))
    first_service = SheetTranscriptionService(
        client=ScriptedLlmClient(), session_factory=session_factory
    )
    await first_service.transcribe_sheet_pages(request=sheet_request(pages=pages))
    second_client = ScriptedLlmClient()
    second_service = SheetTranscriptionService(
        client=second_client, session_factory=session_factory
    )

    result = await second_service.transcribe_sheet_pages(request=sheet_request(pages=pages))

    assert second_client.requests == []
    assert result.tokens_used == 0
    assert all(isinstance(page, ReadSheetPage) for page in result.pages)
    assert stored_transcription_count(session_factory) == 2


async def test_a_failed_page_fails_alone_and_is_not_stored(
    session_factory: sessionmaker[Session],
) -> None:
    client = ScriptedLlmClient(outcomes=[refusal()])
    service = SheetTranscriptionService(client=client, session_factory=session_factory)
    request = sheet_request(pages=(sheet_page(page_number=1), sheet_page(page_number=2)))

    result = await service.transcribe_sheet_pages(request=request)

    assert result.pages[0] == FailedPage(page_number=1, reason=PageFailureReason.REFUSED)
    assert isinstance(result.pages[1], ReadSheetPage)
    assert readability_of(result) is SheetReadability.READABLE
    assert result.tokens_used == 2 * SCRIPTED_TOKENS_PER_CALL
    assert stored_transcription_count(session_factory) == 1


async def test_the_page_log_names_job_page_and_outcome_but_no_sheet_contents(
    session_factory: sessionmaker[Session], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    client = ScriptedLlmClient(outcomes=[refusal()])
    service = SheetTranscriptionService(client=client, session_factory=session_factory)

    await service.transcribe_sheet_pages(request=sheet_request(pages=(sheet_page(page_number=3),)))

    assert f"Page failed job_id={JOB_ID} page_number=3 reason=refused" in caplog.text
    assert SHEET_CONTENT not in caplog.text


async def test_after_the_budget_is_used_up_only_stored_results_are_read(
    session_factory: sessionmaker[Session],
) -> None:
    client = ScriptedLlmClient()
    service = SheetTranscriptionService(client=client, session_factory=session_factory)
    one_call_budget = InMemorySheetBudget(
        token_limit=SCRIPTED_TOKENS_PER_CALL, tokens_already_used=0
    )
    pages = (
        sheet_page(page_number=1, image_text="first image"),
        sheet_page(page_number=2, image_text="second image"),
        sheet_page(page_number=3, image_text="first image"),
    )

    result = await service.transcribe_sheet_pages(
        request=sheet_request(pages=pages, budget=one_call_budget)
    )

    assert len(client.requests) == 1
    assert isinstance(result.pages[0], ReadSheetPage)
    assert result.pages[1] == FailedPage(page_number=2, reason=PageFailureReason.BUDGET_EXCEEDED)
    assert isinstance(result.pages[2], ReadSheetPage)


def earlier_result() -> StoredTranscription:
    return StoredTranscription(
        output=validated_voiced(sample_voiced_page_output(measures=[])),
        schema_version=VOICED_SCHEMA_VERSION,
        provenance=LlmCallProvenance(
            provider=LlmProvider.OPENAI,
            model=SETTINGS.model,
            prompt_version=VOICED_PROMPT_VERSION,
            timestamp=datetime(2026, 12, 20, tzinfo=UTC),
            input_tokens=1,
            output_tokens=1,
        ),
    )


async def test_a_stored_result_that_no_longer_matches_the_schema_fails_only_its_page(
    session_factory: sessionmaker[Session],
) -> None:
    broken_page = sheet_page(page_number=1)
    cache_key = multi_staff_cache_key(
        page=PageImageWithLayout(
            image_hash=content_hash_of_bytes(broken_page.png_bytes), page_layout=None
        ),
        settings=SETTINGS,
        provider=LlmProvider.OPENAI,
    )
    broken_record = replace(
        transcription_record_from_result(cache_key=cache_key, result=earlier_result()),
        output_json='{"staves": "not a list"}',
    )
    with session_factory() as session:
        StoredTranscriptionRepository(session=session).save_transcription(broken_record)
        session.commit()
    client = ScriptedLlmClient()
    service = SheetTranscriptionService(client=client, session_factory=session_factory)
    pages = (broken_page, sheet_page(page_number=2))

    result = await service.transcribe_sheet_pages(request=sheet_request(pages=pages))

    assert result.pages[0] == FailedPage(page_number=1, reason=PageFailureReason.INVALID_OUTPUT)
    assert isinstance(result.pages[1], ReadSheetPage)


async def test_a_stored_result_read_with_another_model_is_not_used(
    session_factory: sessionmaker[Session],
) -> None:
    pages = (sheet_page(page_number=1),)
    service = SheetTranscriptionService(client=ScriptedLlmClient(), session_factory=session_factory)
    await service.transcribe_sheet_pages(request=sheet_request(pages=pages))
    other_model_settings = replace(SETTINGS, model="gpt-other")

    with pytest.raises(StoredTranscriptionMissingError):
        service.transcribed_pages_from_stored_results(
            pages=(stored_image_of(pages[0]),), settings=other_model_settings
        )


async def test_the_layout_of_a_page_is_sent_and_finds_its_stored_result_again(
    session_factory: sessionmaker[Session],
) -> None:
    page = sheet_page(page_number=1, page_layout=page_layout_with_staff_counts(4, 4))
    client = ScriptedLlmClient()
    service = SheetTranscriptionService(client=client, session_factory=session_factory)

    first_run = await service.transcribe_sheet_pages(request=sheet_request(pages=(page,)))
    stored_pages = service.transcribed_pages_from_stored_results(
        pages=(stored_image_of(page),), settings=SETTINGS
    )

    [request] = client.requests
    assert "- System 2: 4 staves" in request.instructions
    assert stored_pages == first_run.pages


def skipping_soprano_choice() -> ReadingChoice:
    sung = ReadingStaffChoice(staff_number=1, performers=(PerformerChoice(name="Soprano"),))
    skipped = ReadingStaffChoice(
        staff_number=2, performers=(PerformerChoice(name="Piano"),), is_skipped=True
    )
    return ReadingChoice(staves=(sung, skipped), metadata=PageMetadata())


def two_staff_sheet_page() -> SheetPage:
    return sheet_page(page_number=1, page_layout=page_layout_with_staff_counts(2))


async def test_a_choice_that_skips_a_staff_is_sent_and_reads_the_page_again(
    session_factory: sessionmaker[Session],
) -> None:
    client = ScriptedLlmClient()
    service = SheetTranscriptionService(client=client, session_factory=session_factory)
    request = sheet_request(pages=(two_staff_sheet_page(),))
    confirmed_request = replace(
        request,
        reading_choice=skipping_soprano_choice(),
    )

    await service.transcribe_sheet_pages(request=request)
    await service.transcribe_sheet_pages(request=confirmed_request)

    first_call, second_call = client.requests
    assert '- Staff 1: "Soprano"' not in first_call.instructions
    assert '- Staff 1: "Soprano"' in second_call.instructions


SETTINGS_WITH_MARKS = replace(SETTINGS, read_marks=True)


def marks_response() -> LlmResponse:
    measure: JsonObject = {
        "system_number": 1,
        "staff_number": 1,
        "measure_number": 1,
        "voices": [
            {"voice_number": 1, "marks": [{"event_number": 1, "mark": "staccato"}], "tuplets": []}
        ],
        "directions": [{"kind": "dynamic", "event_number": 1, "dynamic": "mf"}],
        "repeat": {"starts_repeat": False, "ends_repeat": False, "ending_numbers": []},
        "signs": sample_signs_output(),
    }
    return LlmResponse(output_text=json.dumps({"measures": [measure]}), usage=SCRIPTED_USAGE)


def assert_first_note_has_the_marks(pages: tuple[ReadSheetPage | FailedPage, ...]) -> None:
    score = score_from_read_pages(
        pages,
        part_assignment=part_assignment_for_pages(pages),
        knowledge=SheetKnowledge(),
    ).score
    [part] = score.parts
    (first_note,) = notes_of_event(part.measures[0].voices[0].events[0])
    assert first_note.articulations == (Articulation.STACCATO,)
    assert [type(direction) for direction in part.measures[0].directions] == [DynamicMark]


async def test_marks_read_in_a_second_call_reach_the_score(
    session_factory: sessionmaker[Session],
) -> None:
    client = ScriptedLlmClient(outcomes=[one_note_page_response(), marks_response()])
    service = SheetTranscriptionService(client=client, session_factory=session_factory)
    page = sheet_page(page_number=1)
    request = replace(sheet_request(pages=(page,)), settings=SETTINGS_WITH_MARKS)

    result = await service.transcribe_sheet_pages(request=request)
    stored_pages = service.transcribed_pages_from_stored_results(
        pages=(stored_image_of(page),), settings=SETTINGS_WITH_MARKS
    )

    assert_first_note_has_the_marks(result.pages)
    assert stored_pages == result.pages
    assert result.tokens_used == 2 * SCRIPTED_TOKENS_PER_CALL
    assert result.page_costs[0].input_tokens == 2 * SCRIPTED_USAGE.input_tokens


async def test_stored_notes_are_reused_when_only_the_marks_are_new(
    session_factory: sessionmaker[Session],
) -> None:
    page = sheet_page(page_number=1)
    notes_only = SheetTranscriptionService(
        client=ScriptedLlmClient(), session_factory=session_factory
    )
    await notes_only.transcribe_sheet_pages(request=sheet_request(pages=(page,)))
    client = ScriptedLlmClient(then=marks_response())
    service = SheetTranscriptionService(client=client, session_factory=session_factory)
    request = replace(sheet_request(pages=(page,)), settings=SETTINGS_WITH_MARKS)

    result = await service.transcribe_sheet_pages(request=request)

    assert len(client.requests) == 1
    assert not result.page_costs[0].from_stored_result
    assert_first_note_has_the_marks(result.pages)


async def test_a_failed_marks_call_keeps_the_notes_and_is_asked_again(
    session_factory: sessionmaker[Session],
) -> None:
    client = ScriptedLlmClient(
        outcomes=[one_note_page_response(), LlmRefusalError(message="no", usage=SCRIPTED_USAGE)],
        then=marks_response(),
    )
    service = SheetTranscriptionService(client=client, session_factory=session_factory)
    request = replace(
        sheet_request(pages=(sheet_page(page_number=1),)), settings=SETTINGS_WITH_MARKS
    )

    first_run = await service.transcribe_sheet_pages(request=request)
    second_run = await service.transcribe_sheet_pages(request=request)

    [first_page] = first_run.pages
    assert isinstance(first_page, ReadSheetPage)
    assert isinstance(first_page.output, VoicedPageOutput)
    assert_first_note_has_the_marks(second_run.pages)
    assert len(client.requests) == 3


SETTINGS_WITH_LYRICS = replace(SETTINGS, read_lyrics=True)


def lyrics_response() -> LlmResponse:
    measure: JsonObject = {
        "system_number": 1,
        "staff_number": 1,
        "measure_number": 1,
        "voice_numbers": [1],
        "verse_number": 1,
        "syllables": [{"event_number": 1, "text": "Herr"}],
    }
    return LlmResponse(output_text=json.dumps({"measures": [measure]}), usage=SCRIPTED_USAGE)


def assert_first_note_is_sung(pages: tuple[ReadSheetPage | FailedPage, ...]) -> None:
    score = score_from_read_pages(
        pages,
        part_assignment=part_assignment_for_pages(pages),
        knowledge=SheetKnowledge(),
    ).score
    [part] = score.parts
    (first_note,) = notes_of_event(part.measures[0].voices[0].events[0])
    assert [lyric.text for lyric in first_note.lyrics] == ["Herr"]


async def test_words_read_in_a_further_call_reach_the_score(
    session_factory: sessionmaker[Session],
) -> None:
    client = ScriptedLlmClient(outcomes=[one_note_page_response(), lyrics_response()])
    service = SheetTranscriptionService(client=client, session_factory=session_factory)
    page = sheet_page(page_number=1)
    request = replace(sheet_request(pages=(page,)), settings=SETTINGS_WITH_LYRICS)

    result = await service.transcribe_sheet_pages(request=request)
    stored_pages = service.transcribed_pages_from_stored_results(
        pages=(stored_image_of(page),), settings=SETTINGS_WITH_LYRICS
    )

    assert_first_note_is_sung(result.pages)
    assert stored_pages == result.pages
    assert result.tokens_used == 2 * SCRIPTED_TOKENS_PER_CALL


async def test_switching_the_answer_format_reads_anew_but_retries_still_find_the_page(
    session_factory: sessionmaker[Session],
) -> None:
    client = ScriptedLlmClient()
    service = SheetTranscriptionService(client=client, session_factory=session_factory)
    page = sheet_page(page_number=1)
    await service.transcribe_sheet_pages(request=sheet_request(pages=(page,)))
    short_settings = replace(SETTINGS, short_answers=True)

    stored_pages = service.transcribed_pages_from_stored_results(
        pages=(stored_image_of(page),), settings=short_settings
    )

    assert [stored_page.page_number for stored_page in stored_pages] == [1]
    short_key = multi_staff_cache_key(
        page=PageImageWithLayout(
            image_hash=content_hash_of_bytes(page.png_bytes), page_layout=None
        ),
        settings=short_settings,
        provider=client.provider,
    )
    with session_factory() as session:
        assert StoredTranscriptionRepository(session=session).find_transcription(short_key) is None


def two_system_page() -> SheetPage:
    """A page with two systems of one staff each."""
    systems = tuple(
        SystemLayout(
            system_number=number,
            staves=(
                StaffLayout(staff_number=1, box=BoundingBox(x0=0.1, y0=top, x1=0.9, y1=top + 0.1)),
            ),
        )
        for number, top in enumerate((0.2, 0.6), start=1)
    )
    return sheet_page(page_number=1, page_layout=PageLayout(systems=systems))


def system_response(*tops: float) -> LlmResponse:
    """One note on each system, numbered from 1, with its measure box starting at each height."""
    output = validated_voiced(sample_one_note_voiced_page())
    staff = output.staves[0]
    staves = tuple(
        staff.model_copy(
            update={
                "system_number": number,
                "measures": (
                    staff.measures[0].model_copy(
                        update={"box": BoundingBoxOutput(x0=0.1, y0=top, x1=0.9, y1=top + 0.1)}
                    ),
                ),
            }
        )
        for number, top in enumerate(tops, start=1)
    )
    answer = output.model_copy(update={"staves": staves})
    return LlmResponse(output_text=answer.model_dump_json(), usage=SCRIPTED_USAGE)


def by_system_request(page: SheetPage) -> SheetTranscriptionRequest:
    settings = replace(SETTINGS, read_by_system=True)
    return replace(sheet_request(pages=(page,)), settings=settings)


async def test_a_page_read_by_system_is_joined_and_found_again_without_a_call(
    session_factory: sessionmaker[Session],
) -> None:
    client = ScriptedLlmClient(outcomes=(system_response(0.2), system_response(0.6)))
    service = SheetTranscriptionService(client=client, session_factory=session_factory)
    page = two_system_page()

    result = await service.transcribe_sheet_pages(request=by_system_request(page))
    stored_pages = service.transcribed_pages_from_stored_results(
        pages=(stored_image_of(page),), settings=SETTINGS
    )

    assert [call.page_image.data for call in client.requests] == [page.png_bytes] * 2
    assert "Read only system 1" in client.requests[0].instructions
    assert "more systems below" in client.requests[1].instructions
    (read_page,) = result.pages
    assert isinstance(read_page, ReadSheetPage)
    assert [staff.system_number for staff in read_page.output.staves] == [1, 2]
    assert stored_pages == result.pages


async def test_a_system_that_fails_fails_the_page_and_keeps_the_other_answer(
    session_factory: sessionmaker[Session],
) -> None:
    client = ScriptedLlmClient(
        outcomes=(LlmRefusalError(message="refused", usage=SCRIPTED_USAGE), system_response(0.6))
    )
    service = SheetTranscriptionService(client=client, session_factory=session_factory)

    result = await service.transcribe_sheet_pages(request=by_system_request(two_system_page()))

    assert result.pages == (FailedPage(page_number=1, reason=PageFailureReason.REFUSED),)
    assert stored_transcription_count(session_factory) == 1


def choice_skipping_a_staff(*, staff_count: int) -> ReadingChoice:
    performers = (PerformerChoice(name="Soprano"),)
    return ReadingChoice(
        staves=tuple(
            ReadingStaffChoice(
                staff_number=number, performers=performers, is_skipped=number == staff_count
            )
            for number in range(1, staff_count + 1)
        ),
        metadata=PageMetadata(),
    )


async def test_a_skipping_choice_that_does_not_fit_is_dropped_and_the_page_read_again(
    session_factory: sessionmaker[Session],
) -> None:
    client = ScriptedLlmClient()
    service = SheetTranscriptionService(client=client, session_factory=session_factory)
    request = sheet_request(pages=(two_staff_sheet_page(),))
    knowledge = SheetKnowledge(choice=choice_skipping_a_staff(staff_count=2))

    result = await service.transcribe_whole_sheet(
        request=replace(request, reading_choice=knowledge.choice)
    )

    first_call, second_call = client.requests
    assert "do not read" in first_call.instructions
    assert "do not read" not in second_call.instructions
    assert result.tokens_used == 2 * SCRIPTED_TOKENS_PER_CALL
    assert len(result.page_costs) == 2
    assert (
        part_assignment_for_pages(result.pages, knowledge=knowledge).survey_notice
        is SurveyNotice.CHOICE_STAFF_COUNT_DIFFERS
    )


async def test_a_page_with_a_system_that_leaves_staves_out_is_read_in_full(
    session_factory: sessionmaker[Session],
) -> None:
    client = ScriptedLlmClient()
    service = SheetTranscriptionService(client=client, session_factory=session_factory)
    page = sheet_page(page_number=1, page_layout=page_layout_with_staff_counts(2, 1))
    knowledge = SheetKnowledge(choice=skipping_soprano_choice())

    await service.transcribe_whole_sheet(
        request=replace(sheet_request(pages=(page,)), reading_choice=knowledge.choice)
    )

    (call,) = client.requests
    assert "do not read" not in call.instructions


def short_marks_response() -> LlmResponse:
    """The marks of `marks_response`, written short."""
    measure = {
        "place": "1.1.1",
        "voices": ["1:staccato"],
        "directions": ["1 dynamic mf"],
        "signs": "",
    }
    return LlmResponse(output_text=json.dumps({"measures": [measure]}), usage=SCRIPTED_USAGE)


def short_lyrics_response() -> LlmResponse:
    """The words of `lyrics_response`, written short."""
    measure = {"place": "1.1.1", "voices": [1], "verse": 1, "syllables": ["1 Herr"]}
    return LlmResponse(output_text=json.dumps({"measures": [measure]}), usage=SCRIPTED_USAGE)


async def test_short_marks_and_words_reach_the_score_and_survive_switching_back(
    session_factory: sessionmaker[Session],
) -> None:
    client = ScriptedLlmClient(
        outcomes=[one_note_page_response(), short_marks_response(), short_lyrics_response()]
    )
    service = SheetTranscriptionService(client=client, session_factory=session_factory)
    page = sheet_page(page_number=1)
    long_settings = replace(SETTINGS, read_marks=True, read_lyrics=True)
    short_settings = replace(long_settings, short_marks_and_lyrics=True)
    request = replace(sheet_request(pages=(page,)), settings=short_settings)

    result = await service.transcribe_sheet_pages(request=request)
    stored_pages = service.transcribed_pages_from_stored_results(
        pages=(stored_image_of(page),), settings=long_settings
    )

    assert_first_note_has_the_marks(result.pages)
    assert_first_note_is_sung(result.pages)
    assert stored_pages == result.pages
    assert [call.output_schema_name for call in client.requests[1:]] == [
        "short_page_marks",
        "short_page_lyrics",
    ]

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
)
from app.domain.score.instruments.voice_type import (
    VoiceType,
)
from app.llm.calls.client import (
    LlmProvider,
    LlmRequest,
    LlmResponse,
)
from app.llm.calls.errors import (
    LlmRefusalError,
)
from app.llm.calls.sheet_budget import (
    InMemorySheetBudget,
)
from app.llm.survey.stage import (
    PageSurveyRequest,
)
from app.services.survey.sheet_survey import (
    SheetSurveyService,
)
from app.storage.engine.database import (
    create_database_engine,
    create_session_factory,
)
from app.storage.repositories.stored_survey_repository import (
    StoredSurveyRepository,
)
from tests.support.sample_surveys import sample_survey_settings, survey_response
from tests.support.scripted_llm_client import (
    SCRIPTED_TOKENS_PER_CALL,
    SCRIPTED_USAGE,
    ScriptedLlmClient,
)

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    # The worker runs the service on asyncio, so the tests do too.
    return "asyncio"


@pytest.fixture
def session_factory(app_settings: AppSettings) -> Iterator[sessionmaker[Session]]:
    engine = create_database_engine(app_settings.database_url)
    yield create_session_factory(engine)
    engine.dispose()


def survey_request(*, budget: InMemorySheetBudget) -> PageSurveyRequest:
    return PageSurveyRequest(
        job_id=JobId(UUID("12345678-1234-5678-1234-567812345678")),
        page_number=1,
        page_image_png=b"page 1",
        settings=sample_survey_settings(),
        budget=budget,
    )


def roomy_budget() -> InMemorySheetBudget:
    return InMemorySheetBudget(token_limit=100_000, tokens_already_used=0)


def used_up_budget() -> InMemorySheetBudget:
    return InMemorySheetBudget(token_limit=1, tokens_already_used=1)


async def test_new_survey_is_converted_and_counts_toward_the_budget(
    session_factory: sessionmaker[Session],
) -> None:
    client = ScriptedLlmClient(outcomes=[survey_response()], answers_surveys_apart=False)
    service = SheetSurveyService(client=client, session_factory=session_factory)
    budget = roomy_budget()

    result = await service.survey_page(request=survey_request(budget=budget))

    assert result.survey.staves[0].performers[0].voice_type is VoiceType.SOPRANO
    assert result.from_stored_answer is False
    assert budget.tokens_used == SCRIPTED_TOKENS_PER_CALL


async def test_second_survey_of_the_same_page_is_free(
    session_factory: sessionmaker[Session],
) -> None:
    client = ScriptedLlmClient(outcomes=[survey_response()], answers_surveys_apart=False)
    service = SheetSurveyService(client=client, session_factory=session_factory)
    first_result = await service.survey_page(request=survey_request(budget=roomy_budget()))

    second_result = await service.survey_page(request=survey_request(budget=used_up_budget()))

    assert len(client.requests) == 1
    assert second_result.from_stored_answer is True
    assert second_result.survey == first_result.survey
    assert second_result.provenance == first_result.provenance
    assert second_result.cache_key == first_result.cache_key


async def test_answer_is_stored_under_the_key_in_the_result(
    session_factory: sessionmaker[Session],
) -> None:
    client = ScriptedLlmClient(outcomes=[survey_response()], answers_surveys_apart=False)
    service = SheetSurveyService(client=client, session_factory=session_factory)

    result = await service.survey_page(request=survey_request(budget=roomy_budget()))

    with session_factory() as session:
        record = StoredSurveyRepository(session=session).find_survey(result.cache_key)
    assert record is not None
    assert record.input_tokens == SCRIPTED_USAGE.input_tokens


async def test_failed_survey_is_not_stored(session_factory: sessionmaker[Session]) -> None:
    refusal = LlmRefusalError(message="Refused.", usage=SCRIPTED_USAGE)
    client = ScriptedLlmClient(outcomes=[refusal, survey_response()], answers_surveys_apart=False)
    service = SheetSurveyService(client=client, session_factory=session_factory)

    with pytest.raises(LlmRefusalError):
        await service.survey_page(request=survey_request(budget=roomy_budget()))
    result = await service.survey_page(request=survey_request(budget=roomy_budget()))

    assert result.from_stored_answer is False


@dataclass(kw_only=True)
class OvertakenLlmClient:
    """While its call runs, another service surveys the same page and stores its answer first."""

    other_service: SheetSurveyService
    requests: list[LlmRequest] = field(default_factory=list[LlmRequest])

    @property
    def provider(self) -> LlmProvider:
        return LlmProvider.OPENAI

    async def complete(self, *, request: LlmRequest) -> LlmResponse:
        self.requests.append(request)
        await self.other_service.survey_page(request=survey_request(budget=roomy_budget()))
        return survey_response()


async def test_answer_another_run_stored_first_is_kept_and_returned(
    session_factory: sessionmaker[Session],
) -> None:
    other_service = SheetSurveyService(
        client=ScriptedLlmClient(
            outcomes=[survey_response(voice_type="alto")], answers_surveys_apart=False
        ),
        session_factory=session_factory,
    )
    overtaken_client = OvertakenLlmClient(other_service=other_service)
    service = SheetSurveyService(client=overtaken_client, session_factory=session_factory)

    overtaken_result = await service.survey_page(request=survey_request(budget=roomy_budget()))
    later_result = await service.survey_page(request=survey_request(budget=roomy_budget()))

    assert len(overtaken_client.requests) == 1
    assert overtaken_result.survey.staves[0].performers[0].voice_type is VoiceType.ALTO
    assert overtaken_result.from_stored_answer is False
    assert later_result.survey == overtaken_result.survey
    assert later_result.from_stored_answer is True

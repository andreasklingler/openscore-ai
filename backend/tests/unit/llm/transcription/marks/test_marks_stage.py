import json
from uuid import UUID

import pytest

from app.domain.jobs.job import (
    JobId,
)
from app.llm.calls.client import (
    LlmResponse,
)
from app.llm.calls.errors import (
    InvalidLlmOutputError,
)
from app.llm.calls.sheet_budget import (
    InMemorySheetBudget,
)
from app.llm.transcription.conversion.page_conversion import (
    UnconvertibleAiOutputError,
)
from app.llm.transcription.marks.marks_stage import (
    run_marks_stage,
)
from app.llm.transcription.notes.page_request import (
    PageTranscriptionRequest,
)
from app.llm.transcription.notes.settings import (
    TranscriptionSettings,
)
from tests.support.scripted_llm_client import SCRIPTED_USAGE, ScriptedLlmClient
from tests.unit.llm.transcription.sample_voiced_outputs import (
    sample_one_note_voiced_page,
    validated_voiced,
)

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_marks_the_score_model_rejects_are_invalid_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def reject(output: object) -> None:
        del output  # what is checked does not matter here
        raise UnconvertibleAiOutputError("the score model rejects the output")

    monkeypatch.setattr(
        "app.llm.transcription.marks.marks_stage.require_marked_output_converts", reject
    )
    answer = LlmResponse(output_text=json.dumps({"measures": []}), usage=SCRIPTED_USAGE)
    request = PageTranscriptionRequest(
        job_id=JobId(UUID("12345678-1234-5678-1234-567812345678")),
        page_number=1,
        page_image_png=b"page",
        settings=TranscriptionSettings(
            model="gpt-test",
            temperature=None,
            max_output_tokens=100,
            timeout_seconds=60,
            max_attempts=1,
            retry_base_delay_seconds=0,
        ),
        budget=InMemorySheetBudget(token_limit=1000, tokens_already_used=0),
        page_layout=None,
    )

    with pytest.raises(InvalidLlmOutputError, match="score model"):
        await run_marks_stage(
            request=request,
            notes=validated_voiced(sample_one_note_voiced_page()),
            client=ScriptedLlmClient(then=answer),
        )

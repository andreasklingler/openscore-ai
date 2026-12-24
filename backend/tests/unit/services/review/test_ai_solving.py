import asyncio
import io
import json
from dataclasses import replace
from uuid import uuid4

from PIL import Image

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.job import (
    JobId,
)
from app.domain.review.ai_solving.resolutions import (
    Certainty,
)
from app.llm.calls.client import (
    LlmResponse,
)
from app.llm.calls.errors import (
    LlmRefusalError,
)
from app.llm.calls.sheet_budget import (
    InMemorySheetBudget,
)
from app.services.review.ai_solving import (
    AiSolver,
    SolvingRequest,
    ai_solving_settings_from_app_settings,
)
from tests.support.sample_part_scores import PartNotes, score_of_parts
from tests.support.scripted_llm_client import SCRIPTED_USAGE, ScriptedLlmClient
from tests.unit.domain.review.ai_solving.builders import (
    SOPRANO_NOTE,
    issue_about,
    two_part_score,
)


def _page_png() -> bytes:
    output = io.BytesIO()
    Image.new("L", (100, 100), color=255).save(output, format="PNG")
    return output.getvalue()


def _request() -> SolvingRequest:
    return SolvingRequest(
        job_id=JobId(uuid4()),
        score=two_part_score(),
        open_issues=(issue_about(SOPRANO_NOTE),),
        page_images={1: _page_png()},
        budget=InMemorySheetBudget(token_limit=10_000, tokens_already_used=0),
    )


def _solver(client: ScriptedLlmClient) -> AiSolver:
    settings = ai_solving_settings_from_app_settings(settings=AppSettings())
    return AiSolver(client=client, settings=settings)


def test_the_ai_gets_the_bar_as_picture_and_text_and_its_verdict_is_kept() -> None:
    verdict = {
        "doubt": 1,
        "choice": "pitch",
        "fix_number": None,
        "pitch": "D4",
        "certainty": "sure",
    }
    answer = LlmResponse(output_text=json.dumps({"verdicts": [verdict]}), usage=SCRIPTED_USAGE)
    client = ScriptedLlmClient(then=answer)

    result = asyncio.run(_solver(client).solve(_request()))

    resolutions = result.resolutions
    assert result.calls[0].prompt_version == "review/v1"

    soprano = next(item for item in resolutions if item.element_id == SOPRANO_NOTE)
    assert soprano.certainty is Certainty.SURE
    assert len(soprano.edits) == 1
    assert client.requests[0].input_text is not None
    assert client.requests[0].page_image.data.startswith(b"\x89PNG")
    assert client.requests[0].reasoning_effort == "low"


def test_a_bar_the_ai_refuses_leaves_its_issues_as_they_are() -> None:
    refusal = LlmRefusalError(message="No.", usage=SCRIPTED_USAGE)
    client = ScriptedLlmClient(then=refusal)

    assert asyncio.run(_solver(client).solve(_request())).resolutions == ()


def test_a_change_that_clashes_gets_a_second_and_last_round() -> None:
    verdict = {
        "doubt": 1,
        "choice": "pitch",
        "fix_number": None,
        "pitch": "D4",
        "certainty": "sure",
    }
    answer = LlmResponse(output_text=json.dumps({"verdicts": [verdict]}), usage=SCRIPTED_USAGE)
    client = ScriptedLlmClient(then=answer)
    score = score_of_parts(
        PartNotes(part_id="P1", name="Soprano", measures=("CCCC",)),
        PartNotes(part_id="P2", name="Alto", measures=("EEEE",)),
        PartNotes(part_id="P3", name="Bass", measures=("CCCC",)),
    )

    result = asyncio.run(_solver(client).solve(replace(_request(), score=score)))

    assert len(client.requests) == len(result.calls) == 2
    assert client.requests[1].input_text is not None
    assert "D4" in client.requests[1].input_text

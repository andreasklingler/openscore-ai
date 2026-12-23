"""Experiment only: read the marks and the words of one page with the cheap model.

Run from `backend/` after `run_compact_test`:
    python -m experiments.run_luna_extras --pdf page.pdf --stored-db old.db --out ../../out
"""

import argparse
import asyncio
import json
import sqlite3
import time
from pathlib import Path
from uuid import uuid4

from openai import AsyncOpenAI

from app.core.config import AppSettings
from app.domain.jobs.content_hash import content_hash_of_bytes
from app.domain.jobs.job import JobId
from app.domain.sheet.sheet_survey import LyricsLanguage
from app.llm.client import LlmRequest
from app.llm.providers.openai_provider import api_input_from_image, api_text_config_from_request
from app.llm.sheet_budget import SheetBudget
from app.llm.transcription.lyrics_request import SungPage, lyrics_llm_request_for_page
from app.llm.transcription.marks_request import marks_llm_request_for_page
from app.llm.transcription.page_request import PageTranscriptionRequest
from app.llm.transcription.settings import transcription_settings_from_app_settings
from app.llm.transcription.voiced_output_schema import VoicedPageOutput
from app.services.page_layout_finding import find_page_layout
from app.services.page_preparation import page_images_from_pdf
from experiments.run_compact_test import TIMEOUT_SECONDS, _dollars

MODEL = "gpt-6-luna"
MAX_OUTPUT_TOKENS = 30000


async def _call(*, client: AsyncOpenAI, request: LlmRequest, out: Path) -> dict[str, object]:
    started = time.monotonic()
    response = await client.responses.create(
        model=request.model,
        instructions=request.instructions,
        input=api_input_from_image(page_image=request.page_image),
        text=api_text_config_from_request(request=request),
        max_output_tokens=request.max_output_tokens,
        timeout=TIMEOUT_SECONDS,
        store=False,
    )
    name = f"luna-{request.output_schema_name}.answer.json"
    (out / name).write_text(response.output_text, encoding="utf-8")
    usage = response.usage
    assert usage is not None
    return {
        "seconds": round(time.monotonic() - started, 1),
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "reasoning_tokens": usage.output_tokens_details.reasoning_tokens,
        "dollars": _dollars(
            model=MODEL, input_tokens=usage.input_tokens, output_tokens=usage.output_tokens
        ),
        "status": response.status,
    }


async def _run(arguments: argparse.Namespace) -> None:
    app_settings = AppSettings()
    assert app_settings.openai_api_key is not None
    with sqlite3.connect(f"file:{arguments.stored_db}?mode=ro", uri=True) as connection:
        stored = connection.execute("select output_json from stored_transcriptions").fetchone()
    notes = VoicedPageOutput.model_validate_json(stored[0])
    page = page_images_from_pdf(pdf_bytes=arguments.pdf.read_bytes(), settings=app_settings)[0]
    settings = transcription_settings_from_app_settings(settings=app_settings)
    page_request = PageTranscriptionRequest(
        job_id=JobId(uuid4()),
        page_number=1,
        page_image_png=page.png_bytes,
        settings=type(settings)(
            model=MODEL,
            temperature=None,
            reasoning_effort=None,
            max_output_tokens=MAX_OUTPUT_TOKENS,
            timeout_seconds=TIMEOUT_SECONDS,
            max_attempts=1,
            retry_base_delay_seconds=1.0,
        ),
        budget=SheetBudget(token_limit=10_000_000),
        page_layout=find_page_layout(page),
    )
    sung = SungPage(
        image_hash=content_hash_of_bytes(page.png_bytes),
        notes=notes,
        lyrics_language=LyricsLanguage.GERMAN,
    )
    requests = {
        "marks": marks_llm_request_for_page(page_request=page_request, notes=notes),
        "lyrics": lyrics_llm_request_for_page(page_request=page_request, page=sung),
    }
    client = AsyncOpenAI(api_key=app_settings.openai_api_key.get_secret_value(), max_retries=0)
    summary: dict[str, object] = {}
    for kind, request in requests.items():
        try:
            summary[kind] = await _call(client=client, request=request, out=arguments.out)
        except Exception as error:  # noqa: BLE001  report any failed call
            summary[kind] = {"error": f"{type(error).__name__}: {error}"[:500]}
        (arguments.out / "luna-extras.json").write_text(json.dumps(summary, indent=2), "utf-8")
        print(kind, json.dumps(summary[kind]), flush=True)


def main() -> None:
    """Read the arguments and make the two calls."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--stored-db", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    asyncio.run(_run(parser.parse_args()))


if __name__ == "__main__":
    main()

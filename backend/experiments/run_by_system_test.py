"""Experiment only, not for merge: read page 1 with the new pipeline and report cost and time.

Run from `backend/`:
    python -m experiments.run_by_system_test --pdf page.pdf --old-db old.db --out out --dry-run
    python -m experiments.run_by_system_test --pdf page.pdf --old-db old.db --out out
Without --dry-run it calls the paid API: two calls for the notes, one for marks, one for lyrics.
"""

import argparse
import asyncio
import difflib
import json
import sqlite3
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from app.core.config import AppSettings
from app.domain.jobs.job import JobId
from app.domain.sheet.sheet_survey import LyricsLanguage
from app.domain.sheet.system_selection import systems_to_read
from app.llm.client import LlmClient, LlmProvider, LlmRequest, LlmResponse
from app.llm.providers.unconfigured_client import create_llm_client_or_stand_in
from app.llm.sheet_budget import InMemorySheetBudget
from app.llm.transcription.settings import transcription_settings_from_app_settings
from app.services.page_layout_finding import find_page_layout
from app.services.page_preparation import page_images_from_pdf
from app.services.sheet_transcription import (
    SheetPage,
    SheetTranscriptionRequest,
    SheetTranscriptionService,
)
from app.storage.database import (
    create_database_engine,
    create_session_factory,
    upgrade_database_to_latest,
)

DOLLARS_PER_MILLION_IN, DOLLARS_PER_MILLION_OUT = 2.0, 10.0


class RecordingClient:
    """Passes calls on and notes tokens, time and the raw answer of each."""

    def __init__(self, *, client: LlmClient, out: Path) -> None:
        self.client, self.out, self.calls = client, out, []

    @property
    def provider(self) -> LlmProvider:
        return self.client.provider

    async def complete(self, *, request: LlmRequest) -> LlmResponse:
        number = len(self.calls) + 1
        record = {"number": number, "schema": request.output_schema_name}
        self.calls.append(record)
        started = time.monotonic()
        try:
            response = await self.client.complete(request=request)
        except Exception as error:
            record["error"] = f"{type(error).__name__}: {error}"[:300]
            raise
        finally:
            record["seconds"] = round(time.monotonic() - started, 1)
        usage = response.usage
        record["input_tokens"], record["output_tokens"] = usage.input_tokens, usage.output_tokens
        record["dollars"] = round(
            (
                usage.input_tokens * DOLLARS_PER_MILLION_IN
                + usage.output_tokens * DOLLARS_PER_MILLION_OUT
            )
            / 1_000_000,
            4,
        )
        (self.out / f"call-{number}-{request.output_schema_name}.json").write_text(
            response.output_text, encoding="utf-8"
        )
        return response


def staff_events(output: dict) -> dict:
    """`(system, staff) -> flat list of events`, to compare two readings."""
    staves = {}
    for staff in output["staves"]:
        events = []
        for measure in staff["measures"]:
            for voice in measure["voices"]:
                for event in voice["events"]:
                    if event["kind"] == "chord":
                        pitch = "+".join(note["pitch"] for note in event["notes"])
                    else:
                        pitch = event.get("pitch", "rest")
                    events.append(f"{pitch}:{event['note_value']}:{event['dots']}")
            events.append("|")
        staves[staff["system_number"], staff["staff_number"]] = events
    return staves


def agreement(*, old: dict, new: dict) -> list:
    old_staves, new_staves = staff_events(old), staff_events(new)
    rows = []
    for key in sorted(old_staves.keys() | new_staves.keys()):
        left, right = old_staves.get(key, []), new_staves.get(key, [])
        matcher = difflib.SequenceMatcher(None, left, right, autojunk=False)
        same = sum(block.size for block in matcher.get_matching_blocks())
        rows.append({"system_staff": key, "old": len(left), "new": len(right), "same": same})
    return rows


async def run(arguments: argparse.Namespace) -> None:
    app_settings = AppSettings()
    out: Path = arguments.out
    out.mkdir(parents=True, exist_ok=True)
    page = page_images_from_pdf(pdf_bytes=arguments.pdf.read_bytes(), settings=app_settings)[0]
    layout = find_page_layout(page)
    systems = systems_to_read(layout)
    print("staves per system:", None if layout is None else layout.staff_counts)
    print("read by system:", systems is not None)
    if arguments.dry_run:
        return
    settings = replace(
        transcription_settings_from_app_settings(settings=app_settings),
        short_answers=True,
        read_by_system=True,
        read_marks=True,
        read_lyrics=True,
        max_output_tokens=14000,
        timeout_seconds=600,
        max_attempts=1,
    )
    database_url = f"sqlite:///{(out / 'test.db').resolve().as_posix()}"
    upgrade_database_to_latest(database_url)
    client = RecordingClient(client=create_llm_client_or_stand_in(app_settings), out=out)
    service = SheetTranscriptionService(
        client=client, session_factory=create_session_factory(create_database_engine(database_url))
    )
    request = SheetTranscriptionRequest(
        job_id=JobId(uuid4()),
        pages=(SheetPage(page_number=1, png_bytes=page.png_bytes, page_layout=layout),),
        settings=settings,
        budget=InMemorySheetBudget(token_limit=110_000, tokens_already_used=0),
        lyrics_language=LyricsLanguage.LATIN,
    )
    started = time.monotonic()
    result = await service.transcribe_sheet_pages(request=request)
    seconds = round(time.monotonic() - started, 1)
    read_page = result.pages[0]
    summary = {
        "seconds_total": seconds,
        "calls": client.calls,
        "dollars": round(sum(call.get("dollars", 0) for call in client.calls), 4),
        "page": type(read_page).__name__,
    }
    if hasattr(read_page, "output"):
        new = read_page.output.model_dump(mode="json")
        (out / "page.json").write_text(json.dumps(new), encoding="utf-8")
        if read_page.lyrics is not None:
            (out / "lyrics.json").write_text(read_page.lyrics.model_dump_json(), encoding="utf-8")
        with sqlite3.connect(f"file:{arguments.old_db}?mode=ro", uri=True) as connection:
            old = json.loads(
                connection.execute("select output_json from stored_transcriptions").fetchone()[0]
            )
        summary["agreement_with_old_reading"] = agreement(old=old, new=new)
        summary["event_kinds_and_mark_fields"] = dict(Counter(mark_fields(new)))
        summary["has_lyrics"] = read_page.lyrics is not None
    else:
        summary["failure"] = str(read_page.reason)
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=1))


def mark_fields(node: object) -> list:
    """Name every filled mark-like field in the page, to count what the marks call added."""
    found = []
    if isinstance(node, dict):
        for key, value in node.items():
            if any(word in key for word in ("mark", "slur", "dynamic", "hairpin", "articulation")):
                if value not in (None, [], False, ""):
                    found.append(key)
            found += mark_fields(value)
    elif isinstance(node, list):
        for item in node:
            found += mark_fields(item)
    return found


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--old-db", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()

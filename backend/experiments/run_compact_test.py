"""Experiment only: read one page in several ways and record tokens, cost and seconds.

Run from `backend/`:
    python -m experiments.run_compact_test --pdf page.pdf --stored-db old.db --out ../../out
Every variant calls the paid API once per image. The run stops before the limit is passed.
"""

import argparse
import asyncio
import io
import json
import sqlite3
import time
from dataclasses import dataclass, replace
from pathlib import Path

from openai import AsyncOpenAI
from PIL import Image

from app.core.config import AppSettings
from app.domain.jobs.content_hash import content_hash_of_bytes
from app.domain.sheet.layout import PageLayout
from app.llm.client import ImageMediaType, LlmImage
from app.llm.providers.openai_provider import api_input_from_image
from app.llm.transcription.page_layout_hint import voiced_layout_hint_hash
from app.llm.transcription.voiced_output_schema import voiced_page_json_schema
from app.llm.transcription.voiced_request import voiced_instructions
from app.services.page_layout_finding import find_page_layout
from app.services.page_preparation import page_images_from_pdf
from experiments.compact_format import (
    BoxStyle,
    CompactPage,
    compact_instructions,
    page_from_compact,
)

BUDGET_DOLLARS = 0.50
PRICES = {"gpt-6.2-sol": (2.0, 10.0), "gpt-6-luna": (0.1, 0.5)}
EXPECTED_INPUT_TOKENS = 9000
TIMEOUT_SECONDS = 900.0
MILLION = 1_000_000


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One way of reading the page. No box style means today's long format."""

    name: str
    model: str
    box_style: BoxStyle | None
    max_output_tokens: int
    split_by_system: bool = False


VARIANTS = (
    Variant(
        name="sol-full-boxes", model="gpt-6.2-sol", box_style=BoxStyle.FULL, max_output_tokens=14000
    ),
    Variant(
        name="luna-full-boxes", model="gpt-6-luna", box_style=BoxStyle.FULL, max_output_tokens=40000
    ),
    Variant(name="luna-long-format", model="gpt-6-luna", box_style=None, max_output_tokens=70000),
    Variant(
        name="sol-x-only", model="gpt-6.2-sol", box_style=BoxStyle.X_ONLY, max_output_tokens=12000
    ),
    Variant(
        name="sol-full-boxes-by-system",
        model="gpt-6.2-sol",
        box_style=BoxStyle.FULL,
        max_output_tokens=10000,
        split_by_system=True,
    ),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Piece:
    """One image to read: the whole page or one system of it."""

    name: str
    png_bytes: bytes
    layout: PageLayout | None


def _dollars(*, model: str, input_tokens: int, output_tokens: int) -> float:
    input_price, output_price = PRICES[model]
    return (input_tokens * input_price + output_tokens * output_price) / MILLION


def _system_pieces(*, png_bytes: bytes, layout: PageLayout) -> list[Piece]:
    """Cut the page between its systems; each piece is told about its one system only."""
    image = Image.open(io.BytesIO(png_bytes))
    bounds = [
        (min(s.box.y0 for s in system.staves), max(s.box.y1 for s in system.staves))
        for system in layout.systems
    ]
    cuts = [0.0]
    cuts += [(upper[1] + lower[0]) / 2 for upper, lower in zip(bounds, bounds[1:], strict=False)]
    cuts.append(1.0)
    pieces: list[Piece] = []
    for index, system in enumerate(layout.systems):
        top, bottom = cuts[index], cuts[index + 1]
        crop = image.crop((0, int(top * image.height), image.width, int(bottom * image.height)))
        buffer = io.BytesIO()
        crop.save(buffer, format="PNG")
        only_system = replace(system, system_number=1)
        pieces.append(
            Piece(
                name=f"system-{index + 1}-{top:.4f}-{bottom:.4f}",
                png_bytes=buffer.getvalue(),
                layout=replace(layout, systems=(only_system,)),
            )
        )
    return pieces


async def _read_piece(
    *, client: AsyncOpenAI, variant: Variant, piece: Piece, out: Path
) -> dict[str, object]:
    instructions = voiced_instructions(page_layout=piece.layout)
    schema: dict[str, object] = dict(voiced_page_json_schema())
    if variant.box_style is not None:
        instructions = compact_instructions(
            verbose_instructions=instructions, box_style=variant.box_style
        )
        schema = CompactPage.model_json_schema()
    started = time.monotonic()
    response = await client.responses.create(
        model=variant.model,
        instructions=instructions,
        input=api_input_from_image(
            page_image=LlmImage(media_type=ImageMediaType.PNG, data=piece.png_bytes)
        ),
        text={"format": {"type": "json_schema", "name": "page", "schema": schema, "strict": True}},
        max_output_tokens=variant.max_output_tokens,
        timeout=TIMEOUT_SECONDS,
        store=False,
    )
    seconds = time.monotonic() - started
    stem = f"{variant.name}.{piece.name}"
    (out / f"{stem}.answer.json").write_text(response.output_text, encoding="utf-8")
    usage = response.usage
    assert usage is not None
    record: dict[str, object] = {
        "piece": piece.name,
        "seconds": round(seconds, 1),
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "reasoning_tokens": usage.output_tokens_details.reasoning_tokens,
        "dollars": _dollars(
            model=variant.model, input_tokens=usage.input_tokens, output_tokens=usage.output_tokens
        ),
        "status": response.status,
    }
    if variant.box_style is not None and response.status == "completed":
        try:
            converted = page_from_compact(
                answer=CompactPage.model_validate_json(response.output_text)
            )
        except ValueError as error:
            record["conversion_error"] = type(error).__name__
        else:
            (out / f"{stem}.page.json").write_text(
                converted.page.model_dump_json(), encoding="utf-8"
            )
            record["unreadable_events"] = converted.unreadable_events
    return record


def _check_same_input(*, stored_db: Path, piece: Piece) -> dict[str, object]:
    """Say whether image and layout hint are the ones the stored reading was made with."""
    with sqlite3.connect(f"file:{stored_db}?mode=ro", uri=True) as connection:
        rows = connection.execute(
            "select image_sha256, layout_hint_sha256 from stored_transcriptions"
        ).fetchall()
    hint_hash = voiced_layout_hint_hash(page_layout=piece.layout)
    image_hash = str(content_hash_of_bytes(piece.png_bytes))
    return {
        "same_image": any(row[0] == image_hash for row in rows),
        "same_layout_hint": any(row[1] == str(hint_hash) for row in rows),
    }


async def _run(arguments: argparse.Namespace) -> None:
    settings = AppSettings()
    assert settings.openai_api_key is not None
    out: Path = arguments.out
    out.mkdir(parents=True, exist_ok=True)
    page = page_images_from_pdf(pdf_bytes=arguments.pdf.read_bytes(), settings=settings)[0]
    layout = find_page_layout(page)
    whole = Piece(name="page", png_bytes=page.png_bytes, layout=layout)
    (out / "page.png").write_bytes(page.png_bytes)
    summary: dict[str, object] = {
        "same_input": _check_same_input(stored_db=arguments.stored_db, piece=whole)
    }
    spent = float(arguments.already_spent)
    client = AsyncOpenAI(api_key=settings.openai_api_key.get_secret_value(), max_retries=0)
    for variant in VARIANTS:
        if arguments.only and variant.name not in arguments.only:
            continue
        pieces = [whole]
        if variant.split_by_system:
            assert layout is not None
            pieces = _system_pieces(png_bytes=page.png_bytes, layout=layout)
        worst_case = len(pieces) * _dollars(
            model=variant.model,
            input_tokens=EXPECTED_INPUT_TOKENS,
            output_tokens=variant.max_output_tokens,
        )
        if spent + worst_case > BUDGET_DOLLARS:
            summary[variant.name] = {"skipped": "would risk passing the budget"}
            continue
        started = time.monotonic()
        try:
            records = await asyncio.gather(
                *(
                    _read_piece(client=client, variant=variant, piece=piece, out=out)
                    for piece in pieces
                )
            )
        except Exception as error:  # noqa: BLE001  any failed call must be counted and reported
            spent += worst_case
            summary[variant.name] = {"error": f"{type(error).__name__}: {error}"[:500]}
        else:
            spent += sum(float(str(record["dollars"])) for record in records)
            summary[variant.name] = {
                "wall_seconds": round(time.monotonic() - started, 1),
                "calls": records,
            }
        summary["spent_dollars_at_most"] = round(spent, 4)
        (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(variant.name, json.dumps(summary[variant.name]), flush=True)


def main() -> None:
    """Read the arguments and run the variants."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--stored-db", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", nargs="*", default=[])
    parser.add_argument("--already-spent", type=float, default=0.0)
    asyncio.run(_run(parser.parse_args()))


if __name__ == "__main__":
    main()

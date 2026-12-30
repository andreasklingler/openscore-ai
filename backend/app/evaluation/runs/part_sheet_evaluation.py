"""Read the part sheets of an evaluation sheet and raise the review issues they would raise.

Each PDF in the sheet's `parts/` folder is read as the worker reads a part sheet. Which part it
is comes from the suggestion the app would show (its file name helps, e.g. `alto.pdf`); a
sheet without a clear suggestion is left out, as a user would have to choose it.
"""

import logging
import uuid
from dataclasses import dataclass

from app.core.config import AppSettings
from app.domain.jobs.job import JobId
from app.domain.jobs.uploads import PdfUnreadableError
from app.domain.part_sheets.comparing.matching import suggested_part_of_sheet
from app.domain.part_sheets.reviewing.issue_builder import ConfirmedPartSheet
from app.domain.part_sheets.reviewing.review_layer import PartSheetComparisonLayer
from app.domain.review.model.issues.review_issue import ReviewIssue
from app.domain.score.basics.provenance import FIRST_PART_SHEET_SOURCE_NUMBER
from app.domain.score.model.score import Score
from app.domain.score.model.source_scores import score_as_source
from app.evaluation.answers.evaluation_set import EvaluationSheet
from app.llm.calls.sheet_budget import InMemorySheetBudget
from app.llm.transcription.notes.settings import transcription_settings_from_app_settings
from app.services.common.page_preparation import page_images_from_pdf
from app.services.reading.arrangement.sheet_arrangement import (
    SheetKnowledge,
    converted_pages,
    part_assignment_for_pages,
    score_from_read_pages,
)
from app.services.reading.pages.page_layout_finding import find_page_layout
from app.services.reading.transcription.sheet_transcription import SheetTranscriptionService
from app.services.reading.transcription.transcription_types import (
    SheetPage,
    SheetReadability,
    SheetTranscriptionRequest,
    sheet_readability_of_pages,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class PartSheetFindings:
    """What the part sheets of one evaluation sheet raise.

    Attributes:
        issues: The review issues of the matched sheets.
        used_sheet_count: Part sheets that were read and matched to a part.
        unused_sheet_count: Part sheets that could not be read or matched.
        tokens_used: Tokens of new AI calls.
    """

    issues: tuple[ReviewIssue, ...] = ()
    used_sheet_count: int = 0
    unused_sheet_count: int = 0
    tokens_used: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class _ReadPartSheet:
    """What was read from one part sheet; no score if it could not be read."""

    score: Score | None
    tokens_used: int


class PartSheetEvaluator:
    """Reads part sheets with the app's reading code and compares them with a score."""

    def __init__(
        self, *, sheet_transcription: SheetTranscriptionService, settings: AppSettings
    ) -> None:
        """Read as the app does, using the app's `settings`."""
        self._sheet_transcription = sheet_transcription
        self._settings = settings

    async def findings(self, *, sheet: EvaluationSheet, score: Score) -> PartSheetFindings:
        """Read every part sheet of `sheet` and compare those that match a part of `score`."""
        confirmed: list[ConfirmedPartSheet] = []
        tokens_used = 0
        part_sheet_paths = sheet.part_sheet_paths
        for source_number, path in enumerate(
            part_sheet_paths, start=FIRST_PART_SHEET_SOURCE_NUMBER
        ):
            read = await self._read(pdf_bytes=path.read_bytes(), source_number=source_number)
            tokens_used += read.tokens_used
            part_id = None
            if read.score is not None:
                part_id = suggested_part_of_sheet(
                    score=score, sheet_score=read.score, upload_file_name=path.name
                )
            if read.score is None or part_id is None:
                problem = "could not be read" if read.score is None else "fits no part clearly"
                logger.warning(
                    "Sheet %s: part sheet %d %s and is not used", sheet.name, source_number, problem
                )
                continue
            confirmed.append(
                ConfirmedPartSheet(
                    source_number=source_number,
                    name=path.name,
                    part_id=part_id,
                    sheet_score=read.score,
                )
            )
        layer = PartSheetComparisonLayer(sheets=tuple(confirmed))
        return PartSheetFindings(
            issues=await layer.run(score),
            used_sheet_count=len(confirmed),
            unused_sheet_count=len(part_sheet_paths) - len(confirmed),
            tokens_used=tokens_used,
        )

    async def _read(self, *, pdf_bytes: bytes, source_number: int) -> _ReadPartSheet:
        try:
            page_images = page_images_from_pdf(pdf_bytes=pdf_bytes, settings=self._settings)
        except PdfUnreadableError:
            return _ReadPartSheet(score=None, tokens_used=0)
        pages = tuple(
            SheetPage(
                page_number=page_image.page_number,
                png_bytes=page_image.png_bytes,
                page_layout=find_page_layout(page_image),
            )
            for page_image in page_images
        )
        request = SheetTranscriptionRequest(
            job_id=JobId(uuid.uuid4()),
            pages=pages,
            settings=transcription_settings_from_app_settings(settings=self._settings),
            budget=InMemorySheetBudget(
                token_limit=self._settings.sheet_token_limit, tokens_already_used=0
            ),
            parallel_pages=self._settings.transcription_parallel_pages,
        )
        result = await self._sheet_transcription.transcribe_whole_sheet(request=request)
        readability = sheet_readability_of_pages(converted_pages(result.pages))
        if readability is not SheetReadability.READABLE:
            return _ReadPartSheet(score=None, tokens_used=result.tokens_used)
        knowledge = SheetKnowledge()
        score = score_from_read_pages(
            result.pages,
            part_assignment=part_assignment_for_pages(result.pages, knowledge=knowledge),
            knowledge=knowledge,
        ).score
        return _ReadPartSheet(
            score=score_as_source(score=score, source_number=source_number),
            tokens_used=result.tokens_used,
        )

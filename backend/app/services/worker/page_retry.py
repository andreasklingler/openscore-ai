"""Page retry in the worker: read one failed page again and save the score as a new version.

The user queues the retry from the review screen; the worker claims it (page `retry_queued` to
`reading`) and runs it here (see "Retrying a page" in docs/spec/modules/review.md):

1. Load the other pages that were read from their stored AI results. They never cost a new
   call and come out exactly as they were read, so decisions on them stay valid.
2. Read the retried page with the AI, with its own token budget.
3. If it was read: add its staves to the first reading's part assignment, assemble the pages,
   replay the accepted fixes in their original order and save the result as the next score
   version. If not: the page fails again with the new reason.

Crash safety: the page stays `reading` until one final transaction stores the outcome (page
status, score version, stale decisions, job back to `ready_for_review`). A crash before that
commit leaves the page `reading`, so crash recovery queues it again; the AI result was stored
at once, so the re-run reads it for free. The job can never be left in `retrying_page` without
work to do.
"""

import asyncio
import logging
from dataclasses import dataclass
from typing import assert_never

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings
from app.domain.jobs.content_hash import ContentHash
from app.domain.jobs.job import JobId, JobPage, JobState, PageFailureReason, PageStatus
from app.domain.jobs.score_versions import ScoreChangeCause
from app.domain.parts.assignment.part_assignment_extension import extended_part_assignment
from app.domain.parts.assignment.reading_choice_application import choice_for_reading
from app.domain.parts.model.part_assignment import PartAssignment
from app.domain.review.corrections.automatic.pre_correction import replay_keeping_decided_bars
from app.domain.score.model.score import Score
from app.domain.shared.validation import InvalidDomainValueError
from app.domain.sheet.pages import FailedPage
from app.domain.sheet.reading_choice import ReadingChoice
from app.domain.sheet.sheet_survey import LyricsLanguage
from app.llm.transcription.notes.settings import (
    TranscriptionSettings,
    transcription_settings_from_app_settings,
)
from app.services.reading.arrangement.job_transcription_progress import (
    ModelTokenLimit,
    OwnLimitTokenBudget,
)
from app.services.reading.arrangement.sheet_arrangement import (
    ReadSheetPage,
    score_from_read_pages,
    staff_readings_of_pages,
)
from app.services.reading.transcription.sheet_transcription import SheetTranscriptionService
from app.services.reading.transcription.transcription_types import (
    IgnorePageProgress,
    SheetTranscriptionRequest,
    StoredPageImage,
    load_sheet_page,
)
from app.services.survey.job_survey import load_sheet_knowledge
from app.storage.engine.file_store import FileStore
from app.storage.repositories.job_repository import JobRepository
from app.storage.repositories.page_repository import PageKey, PageRepository, page_key_of
from app.storage.repositories.review_decision_repository import ReviewDecisionRepository
from app.storage.repositories.score_version_repository import ScoreVersionRepository

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class PageRetryDependencies:
    """What a page retry needs to reach the database, the files and the AI.

    Attributes:
        session_factory: Opens database sessions.
        file_store: Loads the page images.
        settings: Transcription settings and `page_retry_token_limit`.
        sheet_transcription: Reads pages and their stored AI results.
        event_loop_runner: Runs the async page reading on the worker's one event loop.
    """

    session_factory: sessionmaker[Session]
    file_store: FileStore
    settings: AppSettings
    sheet_transcription: SheetTranscriptionService
    event_loop_runner: asyncio.Runner


@dataclass(frozen=True, slots=True, kw_only=True)
class _OtherPages:
    """The pages of the sheet besides the retried one, as assembly takes them.

    Attributes:
        read_pages: The pages that were read, from their stored AI results.
        failed_pages: The pages that failed and are not part of this retry.
    """

    read_pages: tuple[ReadSheetPage, ...]
    failed_pages: tuple[FailedPage, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _RetriedSheet:
    """The sheet assembled again after a retry, with the assignment it was built with."""

    score: Score
    part_assignment: PartAssignment


class PageRetryRunner:
    """Runs claimed page retries, one at a time, for the worker."""

    def __init__(self, *, dependencies: PageRetryDependencies) -> None:
        """Use the given database, file store, settings and transcription service."""
        self._session_factory = dependencies.session_factory
        self._file_store = dependencies.file_store
        self._settings = dependencies.settings
        self._sheet_transcription = dependencies.sheet_transcription
        self._event_loop_runner = dependencies.event_loop_runner

    def run_claimed_retry(self, claimed_page: JobPage) -> None:
        """Read the claimed page again and store the outcome; the job returns to review.

        An unexpected error fails only the page, with `internal_error`: the job keeps its score
        and decisions, so the user's review is never lost because of one page.

        Args:
            claimed_page: The page the worker just moved from `retry_queued` to `reading`.
        """
        page = page_key_of(claimed_page)
        logger.info("Job %s page %d is read again", page.job_id, page.page_number)
        try:
            self._retry_page(page=page, claimed_page=claimed_page)
        # Any other error is a bug, a broken volume or a stored result that no longer fits.
        # Catching everything keeps the review and the worker alive. Only the error type is
        # logged: messages and tracebacks may contain sheet contents.
        except Exception as error:  # noqa: BLE001 - see the comment above
            logger.error(
                "Job %s page %d retry failed with unexpected %s",
                page.job_id,
                page.page_number,
                type(error).__name__,
            )
            self._fail_retry(page=page, failure_reason=PageFailureReason.INTERNAL_ERROR)

    def _retry_page(self, *, page: PageKey, claimed_page: JobPage) -> None:
        """Load the other pages, read the claimed one, then save or fail the retry."""
        transcription_settings = transcription_settings_from_app_settings(settings=self._settings)
        reading_choice = self._choice_the_pages_were_read_with(page)
        other_pages = self._load_other_pages(
            page=page, settings=transcription_settings, reading_choice=reading_choice
        )
        retried_page = self._read_retried_page(
            claimed_page=claimed_page,
            settings=transcription_settings,
            reading_choice=reading_choice,
        )
        match retried_page:
            case ReadSheetPage():
                all_pages = (*other_pages.read_pages, *other_pages.failed_pages, retried_page)
                self._save_retried_score(
                    page=page, retried_sheet=self._retried_sheet(page=page, pages=all_pages)
                )
            case FailedPage():
                logger.info(
                    "Job %s page %d failed again: %s",
                    page.job_id,
                    page.page_number,
                    retried_page.reason,
                )
                self._fail_retry(page=page, failure_reason=retried_page.reason)
            case _:
                assert_never(retried_page)

    def _choice_the_pages_were_read_with(self, page: PageKey) -> ReadingChoice | None:
        """Return the confirmed choice the other pages of the sheet were read with, if any."""
        with self._session_factory() as session:
            choice = load_sheet_knowledge(session=session, job_id=page.job_id).choice
            first_assignment = JobRepository(session=session).get_part_assignment(page.job_id)
        if first_assignment is None:
            return choice
        return choice_for_reading(choice=choice, part_assignment=first_assignment)

    def _lyrics_language(self, job_id: JobId) -> LyricsLanguage | None:
        """The language the words of the sheet are read with."""
        with self._session_factory() as session:
            return load_sheet_knowledge(session=session, job_id=job_id).lyrics_language()

    def _retried_sheet(
        self, *, page: PageKey, pages: tuple[ReadSheetPage | FailedPage, ...]
    ) -> _RetriedSheet:
        """Assemble all pages, keeping the parts the first reading gave their staves.

        Raises:
            InvalidDomainValueError: If the job has no stored part assignment.
        """
        with self._session_factory() as session:
            first_assignment = JobRepository(session=session).get_part_assignment(page.job_id)
            knowledge = load_sheet_knowledge(session=session, job_id=page.job_id)
        if first_assignment is None:
            message = f"job {page.job_id} has no stored part assignment"
            raise InvalidDomainValueError(message)
        part_assignment = extended_part_assignment(
            first_assignment=first_assignment, readings=staff_readings_of_pages(pages)
        )
        score = score_from_read_pages(
            pages, part_assignment=part_assignment, knowledge=knowledge
        ).score
        return _RetriedSheet(score=score, part_assignment=part_assignment)

    def _load_other_pages(
        self,
        *,
        page: PageKey,
        settings: TranscriptionSettings,
        reading_choice: ReadingChoice | None,
    ) -> _OtherPages:
        """Load every other page: read ones from their stored results, failed ones as failed.

        Raises:
            StoredTranscriptionMissingError: If a read page has no stored result any more.
        """
        with self._session_factory() as session:
            page_repository = PageRepository(session=session)
            pages = page_repository.list_pages(page.job_id)
            knowledge = load_sheet_knowledge(session=session, job_id=page.job_id)
            other_pages = [
                job_page for job_page in pages if job_page.page_number != page.page_number
            ]
            images_of_read_pages = tuple(
                StoredPageImage(
                    page_number=job_page.page_number,
                    image_hash=ContentHash(sha256_hex=job_page.image_sha256),
                    page_layout=page_repository.get_page_layout(page_key_of(job_page)),
                    lyrics_language=knowledge.lyrics_language(),
                )
                for job_page in other_pages
                if job_page.status is PageStatus.OK
            )
        read_pages = self._sheet_transcription.transcribed_pages_from_stored_results(
            pages=images_of_read_pages,
            settings=settings,
            reading_choice=reading_choice,
        )
        failed_pages = tuple(
            _failed_page_of(job_page)
            for job_page in other_pages
            if job_page.status is not PageStatus.OK
        )
        return _OtherPages(read_pages=read_pages, failed_pages=failed_pages)

    def _read_retried_page(
        self,
        *,
        claimed_page: JobPage,
        settings: TranscriptionSettings,
        reading_choice: ReadingChoice | None,
    ) -> ReadSheetPage | FailedPage:
        """Read the page with the AI, or from a stored result, within the retry's budget.

        The page is read with the layout stored when it was prepared; it is not analyzed again.
        The page keeps its status `reading` while it is read: the outcome is stored only by the
        final transaction. A stored result of this page is used when there is one, so the re-run
        after a crash is free; a stored result that the conversion rejects therefore fails
        every retry of the page with `internal_error` until the conversion is fixed.
        """
        with self._session_factory() as session:
            page_layout = PageRepository(session=session).get_page_layout(page_key_of(claimed_page))
        sheet_page = load_sheet_page(
            page=claimed_page, page_layout=page_layout, file_store=self._file_store
        )
        budget = OwnLimitTokenBudget(
            job_id=claimed_page.job_id,
            session_factory=self._session_factory,
            model_limit=ModelTokenLimit(
                model=settings.model, token_limit=self._settings.page_retry_token_limit
            ),
        )
        request = SheetTranscriptionRequest(
            job_id=claimed_page.job_id,
            pages=(sheet_page,),
            settings=settings,
            budget=budget,
            progress=IgnorePageProgress(),
            reading_choice=reading_choice,
            lyrics_language=self._lyrics_language(claimed_page.job_id),
        )
        reading = self._sheet_transcription.transcribe_sheet_pages(request=request)
        result = self._event_loop_runner.run(reading)
        logger.info(
            "Job %s page %d was read again using %d new tokens",
            claimed_page.job_id,
            claimed_page.page_number,
            result.tokens_used,
        )
        return result.pages[0]

    def _save_retried_score(self, *, page: PageKey, retried_sheet: _RetriedSheet) -> None:
        """Replay the accepted fixes and save the next version, all in one transaction.

        The same transaction marks the page `ok`, deletes the decisions that no longer fit and
        moves the job back to `ready_for_review`. No decision can be saved meanwhile, because
        decisions need the job in `ready_for_review`.
        """
        job_id = page.job_id
        with self._session_factory() as session:
            decision_repository = ReviewDecisionRepository(session=session)
            decisions = decision_repository.list_decisions(job_id)
            score_version_repository = ScoreVersionRepository(session=session)
            current_version = score_version_repository.get_current_version(job_id)
            replay = replay_keeping_decided_bars(
                score=retried_sheet.score,
                previous_score=current_version.score,
                decisions=decisions,
            )
            for stale_decision in replay.stale_decisions:
                decision_repository.delete_decision(job_id=job_id, issue_id=stale_decision.issue_id)
            saved_version = score_version_repository.save_next_version(
                job_id=job_id, score=replay.score, based_on_version=current_version.version
            )
            score_version_repository.record_cause(
                saved=saved_version, cause=ScoreChangeCause.PAGE_RETRY
            )
            PageRepository(session=session).set_page_status(page=page, status=PageStatus.OK)
            JobRepository(session=session).save_part_assignment(
                job_id=job_id, part_assignment=retried_sheet.part_assignment
            )
            _return_job_to_review(session=session, job_id=job_id)
            session.commit()
        logger.info(
            "Job %s page %d was read again; saved score version %d, %d fixes no longer fit",
            job_id,
            page.page_number,
            saved_version.version,
            len(replay.stale_decisions),
        )

    def _fail_retry(self, *, page: PageKey, failure_reason: PageFailureReason) -> None:
        """Fail the page with `failure_reason` and return the job to review, unchanged."""
        with self._session_factory() as session:
            PageRepository(session=session).mark_page_failed(
                page=page, failure_reason=failure_reason
            )
            _return_job_to_review(session=session, job_id=page.job_id)
            session.commit()


def _failed_page_of(page: JobPage) -> FailedPage:
    """The page as assembly takes a failed page.

    Raises:
        InvalidDomainValueError: If the page is not `failed`: while a job retries a page, its
            other pages are `ok` or `failed`.
    """
    if page.failure_reason is None:
        message = f"page {page.page_number} is {page.status}, expected ok or failed"
        raise InvalidDomainValueError(message)
    return FailedPage(page_number=page.page_number, reason=page.failure_reason)


def _return_job_to_review(*, session: Session, job_id: JobId) -> None:
    """Move the job from `retrying_page` back to `ready_for_review`."""
    JobRepository(session=session).move_job_from_state(
        job_id=job_id, from_state=JobState.RETRYING_PAGE, to_state=JobState.READY_FOR_REVIEW
    )

"""The job worker: claims work from the database and runs the pipeline on it.

One worker process runs next to the API (docs/adr/0002-job-queue-in-the-database.md). It
polls the database and runs one piece of work at a time: a queued page retry first, because
the user waits for it on the review screen, then a job whose parts the user just confirmed,
then a waiting part sheet, then a matched sheet to check against the score, otherwise the
oldest uploaded job. For a job it prepares the pages, surveys the sheet, reads the pages with
the AI, several at once, assembles the score
and saves it as version 1 (see the worker in docs/spec/modules/jobs-and-storage.md). A job
the user wants to check first pauses after the survey.
Page retries run in `app.services.worker.page_retry`, part sheets in
`app.services.part_sheets.part_sheet_reading`.
"""

import asyncio
import logging
import threading
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import assert_never

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings
from app.domain.jobs.content_hash import ContentHash
from app.domain.jobs.job import Job, JobFailureReason, JobId, JobPage, JobState
from app.domain.jobs.uploads import PdfUnreadableError
from app.domain.parts.model.part_assignment import SurveyNotice
from app.llm.calls.client import LlmClient
from app.llm.transcription.notes.settings import transcription_settings_from_app_settings
from app.services.checking.check_settings import review_check_settings_from_app_settings
from app.services.common.page_preparation import page_images_from_pdf
from app.services.part_sheets.part_sheet_checking import (
    PartSheetChecker,
    PartSheetCheckerDependencies,
)
from app.services.part_sheets.part_sheet_reading import PartSheetReader, PartSheetReaderDependencies
from app.services.reading.arrangement.job_transcription_progress import (
    JobPageProgress,
    JobTokenBudget,
    ModelTokenLimit,
)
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
    SheetTranscriptionResult,
    load_sheet_page,
    sheet_readability_of_pages,
)
from app.services.review.ai_solving import (
    AiSolver,
    SolvingRequest,
    SolvingResult,
    ai_solving_settings_from_app_settings,
)
from app.services.review.review_service import (
    ReviewService,
    UnsavedReading,
)
from app.services.survey.job_survey import load_sheet_knowledge
from app.services.survey.sheet_survey import SheetSurveyService
from app.services.survey.sheet_survey_step import SheetSurveyStep, SheetSurveyStepDependencies
from app.services.worker.page_retry import PageRetryDependencies, PageRetryRunner
from app.storage.engine.file_store import FileStore
from app.storage.repositories.ai_resolution_repository import AiResolutionRepository
from app.storage.repositories.job_repository import JobRepository
from app.storage.repositories.page_repository import (
    PageKey,
    PageRepository,
    PreparedPage,
    page_key_of,
)
from app.storage.repositories.part_sheet_repository import PartSheetRepository
from app.storage.repositories.score_version_repository import ScoreVersionRepository

logger = logging.getLogger(__name__)

# The running states whose jobs crash recovery restarts. Restarting a `surveying` or
# `transcribing` job prepares its pages again and takes the survey and the readings from the
# stored AI results, so what was answered before the crash is not paid again.
RECOVERED_JOB_STATES = frozenset({JobState.PREPARING, JobState.SURVEYING, JobState.TRANSCRIBING})


class WorkerLane(StrEnum):
    """Which work a worker takes. Overnight jobs wait hours, so they have a lane of their own."""

    EVERYTHING = "everything"
    DAYTIME = "daytime"
    """Everything except reading overnight jobs."""
    OVERNIGHT = "overnight"
    """Only reading the overnight jobs whose parts are confirmed."""


_READ_OVERNIGHT_VALUES_BY_LANE: dict[WorkerLane, frozenset[bool]] = {
    WorkerLane.EVERYTHING: frozenset({False, True}),
    WorkerLane.DAYTIME: frozenset({False}),
    WorkerLane.OVERNIGHT: frozenset({True}),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkerDependencies:
    """What the worker needs to reach the database, the files and the AI.

    Attributes:
        session_factory: Opens database sessions.
        file_store: Loads uploaded PDFs and stores and loads page images.
        settings: Rendering resolution, poll interval, transcription settings and the sheet
            token limit.
        llm_client: Reads the pages; one client for the life of the worker.
        event_loop_runner: Runs the async page reading. One event loop for the life of the
            worker, because the AI client's connection pool belongs to the loop it was first
            used on. The caller closes it when the worker stops.
        lane: Which work this worker takes.
    """

    session_factory: sessionmaker[Session]
    file_store: FileStore
    settings: AppSettings
    llm_client: LlmClient
    event_loop_runner: asyncio.Runner
    lane: WorkerLane = WorkerLane.EVERYTHING


class JobWorker:
    """Runs jobs one at a time until it is told to stop."""

    def __init__(self, *, dependencies: WorkerDependencies) -> None:
        """Use the given database, file store, settings and AI client."""
        self._session_factory = dependencies.session_factory
        self._file_store = dependencies.file_store
        self._settings = dependencies.settings
        self._event_loop_runner = dependencies.event_loop_runner
        self._llm_client = dependencies.llm_client
        self._lane = dependencies.lane
        self._sheet_transcription = SheetTranscriptionService(
            client=dependencies.llm_client, session_factory=dependencies.session_factory
        )
        self._sheet_survey_step = SheetSurveyStep(
            dependencies=SheetSurveyStepDependencies(
                session_factory=dependencies.session_factory,
                settings=dependencies.settings,
                sheet_survey=SheetSurveyService(
                    client=dependencies.llm_client,
                    session_factory=dependencies.session_factory,
                ),
                event_loop_runner=dependencies.event_loop_runner,
            )
        )
        self._page_retry_runner = PageRetryRunner(
            dependencies=PageRetryDependencies(
                session_factory=dependencies.session_factory,
                file_store=dependencies.file_store,
                settings=dependencies.settings,
                sheet_transcription=self._sheet_transcription,
                event_loop_runner=dependencies.event_loop_runner,
            )
        )
        self._part_sheet_reader = PartSheetReader(
            dependencies=PartSheetReaderDependencies(
                session_factory=dependencies.session_factory,
                file_store=dependencies.file_store,
                settings=dependencies.settings,
                sheet_transcription=self._sheet_transcription,
                event_loop_runner=dependencies.event_loop_runner,
            )
        )

        self._part_sheet_checker = PartSheetChecker(
            dependencies=PartSheetCheckerDependencies(
                session_factory=dependencies.session_factory,
                file_store=dependencies.file_store,
                settings=dependencies.settings,
                llm_client=dependencies.llm_client,
                event_loop_runner=dependencies.event_loop_runner,
            )
        )

    def recover_interrupted_jobs(self) -> None:
        """Restart jobs, page retries and part sheets a crash interrupted, up to the limits.

        Call once at start, before any job is claimed. Work that was recovered too often fails
        instead (docs/spec/modules/jobs-and-storage.md#worker): a job with `internal_error`, a
        page retry with `worker_crashed`. Logs carry ids, page numbers and counts only.
        """
        self._recover_interrupted_jobs()
        self._recover_interrupted_page_retries()
        self._recover_interrupted_part_sheets()

    def _recover_interrupted_jobs(self) -> None:
        """Return interrupted jobs to `uploaded`, or fail those at the recovery limit."""
        with self._session_factory() as session:
            job_recovery = JobRepository(session=session).recover_interrupted_jobs(
                interrupted_states=RECOVERED_JOB_STATES
            )
            session.commit()
        for restarted_job in job_recovery.restarted_jobs:
            logger.warning(
                "Job %s was interrupted; it runs again (recovery %d)",
                restarted_job.id,
                restarted_job.recovery_count,
            )
        for failed_job in job_recovery.failed_jobs:
            logger.error(
                "Job %s failed: interrupted again after %d recoveries",
                failed_job.id,
                failed_job.recovery_count,
            )

    def _recover_interrupted_page_retries(self) -> None:
        """Queue interrupted page retries again, or fail those at the recovery limit.

        A failed retry returns its job to `ready_for_review` in the same transaction, so the
        job keeps its score and decisions and the user sees the page as failed.
        """
        with self._session_factory() as session:
            page_recovery = PageRepository(session=session).recover_interrupted_page_retries()
            job_repository = JobRepository(session=session)
            for failed_page in page_recovery.failed_pages:
                job_repository.set_job_state(
                    job_id=failed_page.job_id, state=JobState.READY_FOR_REVIEW
                )
            session.commit()
        for requeued_page in page_recovery.requeued_pages:
            logger.warning(
                "Job %s page %d retry was interrupted; it is queued again (recovery %d)",
                requeued_page.job_id,
                requeued_page.page_number,
                requeued_page.retry_recovery_count,
            )
        for failed_page in page_recovery.failed_pages:
            logger.error(
                "Job %s page %d retry failed: interrupted again after %d recoveries",
                failed_page.job_id,
                failed_page.page_number,
                failed_page.retry_recovery_count,
            )

    def _recover_interrupted_part_sheets(self) -> None:
        """Queue interrupted part sheets again, or fail those at the recovery limit."""
        with self._session_factory() as session:
            repository = PartSheetRepository(session=session)
            recovery = repository.recover_interrupted()
            repository.recover_interrupted_checks()
            session.commit()
        for sheet in recovery.requeued:
            logger.warning(
                "Job %s part sheet %d was interrupted; it is read again (recovery %d)",
                sheet.job_id,
                sheet.source_number,
                sheet.recovery_count,
            )
        for sheet in recovery.failed:
            logger.error(
                "Job %s part sheet %d failed: interrupted again after %d recoveries",
                sheet.job_id,
                sheet.source_number,
                sheet.recovery_count,
            )

    def run_until_stopped(self, *, stop_event: threading.Event) -> None:
        """Run work until `stop_event` is set, waiting the poll interval whenever idle."""
        poll_interval_seconds = self._settings.worker_poll_interval_seconds
        while not stop_event.is_set():
            has_run_work = self.run_next_work()
            if not has_run_work:
                stop_event.wait(timeout=poll_interval_seconds)

    def run_next_work(self) -> bool:
        """Run the oldest page retry, confirmed job, part sheet, check or uploaded job, in order.

        Page retries go first: the user waits for them on the review screen, and one retry
        reads a single page. Confirmed jobs go before new ones, because the user just asked
        for them. Part sheets come before new jobs too: they belong to a job under review.
        The overnight lane takes only confirmed overnight jobs. Return whether there was
        anything to run.
        """
        if self._lane is WorkerLane.OVERNIGHT:
            return self.run_next_confirmed_job()
        if self.run_next_page_retry():
            return True
        if self.run_next_confirmed_job():
            return True
        if self.run_next_part_sheet():
            return True
        if self.run_next_part_sheet_check():
            return True
        return self.run_next_job()

    def run_next_part_sheet(self) -> bool:
        """Claim the oldest uploaded part sheet and read it. Return whether there was one."""
        with self._session_factory() as session:
            part_sheet = PartSheetRepository(session=session).claim_oldest_uploaded()
            session.commit()
        if part_sheet is None:
            return False
        self._part_sheet_reader.read_claimed_part_sheet(part_sheet)
        return True

    def run_next_part_sheet_check(self) -> bool:
        """Claim the oldest waiting part sheet check and run it. Return whether there was one."""
        if not self._settings.review_ai_solving_enabled:
            return False
        with self._session_factory() as session:
            part_sheet = PartSheetRepository(session=session).claim_oldest_waiting_check()
            session.commit()
        if part_sheet is None:
            return False
        self._part_sheet_checker.run_claimed_check(part_sheet)
        return True

    def run_next_page_retry(self) -> bool:
        """Claim the oldest queued page retry and run it. Return whether there was one to run.

        A retry never fails its job: whatever goes wrong fails only the page, and the job
        returns to `ready_for_review` with its score and decisions.
        """
        claimed_page = self._claim_oldest_queued_page_retry()
        if claimed_page is None:
            return False
        self._page_retry_runner.run_claimed_retry(claimed_page)
        return True

    def run_next_job(self) -> bool:
        """Claim the oldest uploaded job and run it. Return whether there was a job to run.

        Steps: prepare the pages, survey the sheet, then either wait for the user to confirm
        the parts, or read the pages (see `_transcribe_pages`).

        A job never stays half done: an unreadable PDF fails it with `pdf_unreadable`, and any
        other error fails it with `internal_error`, so a broken job does not run again on every
        restart. A page the AI could not read fails only that page.
        """
        job = self._claim_oldest_uploaded_job()
        if job is None:
            return False
        logger.info("Job %s claimed", job.id)
        with self._failing_the_job_on_error(job.id):
            self._prepare_pages(job)
            next_state = self._survey_sheet(job.id)
            if next_state is JobState.TRANSCRIBING:
                self._transcribe_pages(job.id)
        return True

    def run_next_confirmed_job(self) -> bool:
        """Claim the oldest waiting job whose parts are confirmed and read it.

        Return whether there was one. Its pages are prepared and surveyed already.
        """
        job = self._claim_oldest_confirmed_job()
        if job is None:
            return False
        logger.info("Job %s claimed after its parts were confirmed", job.id)
        with self._failing_the_job_on_error(job.id):
            self._transcribe_pages(job.id)
        return True

    @contextmanager
    def _failing_the_job_on_error(self, job_id: JobId) -> Generator[None]:
        """Fail the job instead of leaving it half done when a step raises."""
        try:
            yield
        except PdfUnreadableError:
            logger.info("Job %s failed: the PDF cannot be read", job_id)
            self._mark_job_failed(job_id=job_id, failure_reason=JobFailureReason.PDF_UNREADABLE)
        # Any other error is a bug or a broken volume. Catching everything keeps the worker
        # alive for the next job, and the job records the failure instead of looping. Only the
        # error type is logged: messages and tracebacks may contain sheet contents.
        except Exception as error:  # noqa: BLE001 - see the comment above
            logger.error("Job %s failed with unexpected %s", job_id, type(error).__name__)
            self._mark_job_failed(job_id=job_id, failure_reason=JobFailureReason.INTERNAL_ERROR)

    def _claim_oldest_queued_page_retry(self) -> JobPage | None:
        """Claim the oldest queued page retry in its own committed transaction."""
        with self._session_factory() as session:
            claimed_page = PageRepository(session=session).claim_oldest_queued_page_retry()
            session.commit()
        return claimed_page

    def _claim_oldest_uploaded_job(self) -> Job | None:
        """Claim the oldest uploaded job in its own committed transaction."""
        with self._session_factory() as session:
            job = JobRepository(session=session).claim_oldest_uploaded_job()
            session.commit()
        return job

    def _claim_oldest_confirmed_job(self) -> Job | None:
        """Claim the oldest confirmed job in its own committed transaction."""
        with self._session_factory() as session:
            job = JobRepository(session=session).claim_oldest_confirmed_job(
                read_overnight_values=_READ_OVERNIGHT_VALUES_BY_LANE[self._lane]
            )
            session.commit()
        return job

    def _prepare_pages(self, job: Job) -> None:
        """Render the job's pages, store images and layouts, move the job to `surveying`.

        Pages are upserted on (job, page number) in one transaction with the state change, so
        a re-run after a crash leaves exactly one row per page.
        """
        pdf_hash = ContentHash(sha256_hex=job.pdf_sha256)
        pdf_bytes = self._file_store.load_pdf(pdf_hash=pdf_hash)
        page_images = page_images_from_pdf(pdf_bytes=pdf_bytes, settings=self._settings)
        # Found before the transaction starts: the analysis takes a while, and an open write
        # transaction would make the API wait.
        page_layouts = [find_page_layout(page_image) for page_image in page_images]
        with self._session_factory() as session:
            job_repository = JobRepository(session=session)
            # The first write takes the database lock, so deleting another job cannot remove
            # a page image between saving it and saving the page that uses it.
            job_repository.set_page_count(job_id=job.id, page_count=len(page_images))
            page_repository = PageRepository(session=session)
            for page_image, page_layout in zip(page_images, page_layouts, strict=True):
                image_hash = self._file_store.save_page_image(png_bytes=page_image.png_bytes)
                page_key = PageKey(job_id=job.id, page_number=page_image.page_number)
                prepared_page = PreparedPage(page=page_key, image_sha256=image_hash.sha256_hex)
                page_repository.save_prepared_page(prepared_page)
                if page_layout is not None:
                    page_repository.save_page_layout(page=page_key, page_layout=page_layout)
            job_repository.set_job_state(job_id=job.id, state=JobState.SURVEYING)
            session.commit()
        logger.info("Job %s prepared %d pages", job.id, len(page_images))

    def _survey_sheet(self, job_id: JobId) -> JobState:
        """Take a first look at the sheet and return the state the job moves to.

        That is `awaiting_choice` for a job the user wants to check first, else
        `transcribing`. A survey that fails or finds no staves never stops the job: there is
        nothing to confirm, so the sheet is read without it.
        """
        job = self._load_job(job_id)
        survey_key = self._sheet_survey_step.survey_sheet_and_return_key(
            job=job, pages=self._load_sheet_pages(job_id)
        )
        with self._session_factory() as session:
            job_repository = JobRepository(session=session)
            if survey_key is not None:
                job_repository.save_survey_key(job_id=job_id, survey_key=survey_key)
            next_state = self._state_after_survey(session=session, job_id=job_id)
            job_repository.set_job_state(job_id=job_id, state=next_state)
            session.commit()
        return next_state

    def _state_after_survey(self, *, session: Session, job_id: JobId) -> JobState:
        """Wait for the user only if they asked to and there are staves to confirm.

        A job run again after a crash keeps the choice already confirmed and does not wait.
        """
        if not JobRepository(session=session).get_check_parts_first(job_id):
            return JobState.TRANSCRIBING
        knowledge = load_sheet_knowledge(session=session, job_id=job_id)
        if knowledge.choice is None and knowledge.survey and knowledge.survey.staves:
            return JobState.AWAITING_CHOICE
        return JobState.TRANSCRIBING

    def _transcribe_pages(self, job_id: JobId) -> None:
        """Read the job's pages, several at once, then finish the job with the result.

        Page statuses and the job's token count are stored while the pages are read, so the
        user sees progress and the budget holds across crashes.
        """
        job = self._load_job(job_id)
        knowledge = self._load_knowledge(job_id)
        request = SheetTranscriptionRequest(
            job_id=job.id,
            pages=self._load_sheet_pages(job_id),
            settings=transcription_settings_from_app_settings(settings=self._settings),
            budget=JobTokenBudget(
                job=job,
                session_factory=self._session_factory,
                model_limit=ModelTokenLimit(
                    model=self._settings.transcription_model,
                    token_limit=self._settings.sheet_token_limit,
                ),
            ),
            progress=JobPageProgress(job_id=job.id, session_factory=self._session_factory),
            parallel_pages=self._settings.transcription_parallel_pages,
            reading_choice=knowledge.choice,
            lyrics_language=knowledge.lyrics_language(),
        )
        reading = self._sheet_transcription.transcribe_whole_sheet(request=request)
        result = self._event_loop_runner.run(reading)
        logger.info("Job %s read its pages using %d new tokens", job.id, result.tokens_used)
        self._finish_transcription(job_id=job.id, result=result, knowledge=knowledge)

    def _load_job(self, job_id: JobId) -> Job:
        """Load the job, with the tokens it used so far."""
        with self._session_factory() as session:
            return JobRepository(session=session).get_job(job_id)

    def _load_knowledge(self, job_id: JobId) -> SheetKnowledge:
        """Load the job's survey and confirmed choice."""
        with self._session_factory() as session:
            return load_sheet_knowledge(session=session, job_id=job_id)

    def _load_sheet_pages(self, job_id: JobId) -> tuple[SheetPage, ...]:
        """Load the job's prepared pages with their images and layouts, in page order."""
        with self._session_factory() as session:
            page_repository = PageRepository(session=session)
            return tuple(
                load_sheet_page(
                    page=page,
                    page_layout=page_repository.get_page_layout(page_key_of(page)),
                    file_store=self._file_store,
                )
                for page in page_repository.list_pages(job_id)
            )

    def _finish_transcription(
        self, *, job_id: JobId, result: SheetTranscriptionResult, knowledge: SheetKnowledge
    ) -> None:
        """Save the assembled score and move on to review, or fail an unreadable sheet."""
        readability = sheet_readability_of_pages(converted_pages(result.pages))
        match readability:
            case SheetReadability.READABLE:
                self._save_first_score_version(job_id=job_id, result=result, knowledge=knowledge)
            case SheetReadability.ALL_PAGES_FAILED:
                self._fail_unreadable_sheet(
                    job_id=job_id, failure_reason=JobFailureReason.ALL_PAGES_FAILED
                )
            case SheetReadability.NO_MUSIC_FOUND:
                self._fail_unreadable_sheet(
                    job_id=job_id, failure_reason=JobFailureReason.NO_MUSIC_FOUND
                )
            case _:
                assert_never(readability)

    def _fail_unreadable_sheet(self, *, job_id: JobId, failure_reason: JobFailureReason) -> None:
        """Fail a job whose pages cannot be assembled, saying why."""
        logger.info("Job %s failed: %s", job_id, failure_reason)
        self._mark_job_failed(job_id=job_id, failure_reason=failure_reason)

    def _save_first_score_version(
        self, *, job_id: JobId, result: SheetTranscriptionResult, knowledge: SheetKnowledge
    ) -> None:
        """Assemble the pages and save version 1 together with `ready_for_review`.

        The part assignment is saved too, for page retries. All happens in one transaction, so
        a crash leaves everything or nothing.
        """
        part_assignment = part_assignment_for_pages(result.pages, knowledge=knowledge)
        pre_correction = score_from_read_pages(
            result.pages, part_assignment=part_assignment, knowledge=knowledge
        )
        if knowledge.survey is None and knowledge.choice is None:
            part_assignment = replace(part_assignment, survey_notice=SurveyNotice.NO_SURVEY)
        score = pre_correction.score
        solving = self._solve_doubts(
            UnsavedReading(job_id=job_id, score=score, part_assignment=part_assignment)
        )
        with self._session_factory() as session:
            AiResolutionRepository(session=session).save_resolutions(
                job_id=job_id, resolutions=solving.resolutions, calls=solving.calls
            )
            ScoreVersionRepository(session=session).save_first_version(job_id=job_id, score=score)
            job_repository = JobRepository(session=session)
            job_repository.save_part_assignment(job_id=job_id, part_assignment=part_assignment)
            job_repository.set_job_state(job_id=job_id, state=JobState.READY_FOR_REVIEW)
            session.commit()
        logger.info(
            "Job %s is ready for review, %d voices of bars corrected",
            job_id,
            pre_correction.corrected_voice_count,
        )

    def _solve_doubts(self, reading: UnsavedReading) -> SolvingResult:
        """Let the AI settle the reading's doubts, if it is switched on.

        Solving is an extra: when it fails, the review simply has all its cases.
        """
        if not self._settings.review_ai_solving_enabled:
            return SolvingResult()
        try:
            return self._event_loop_runner.run(self._checked_and_solved(reading))
        # Any error here is a bug or a broken file; the reading must not be lost to it. Only the
        # error type is logged: messages and tracebacks may contain sheet contents.
        except Exception as error:  # noqa: BLE001 - see the comment above
            logger.error("Job %s not solved: %s", reading.job_id, type(error).__name__)
            return SolvingResult()

    async def _checked_and_solved(self, reading: UnsavedReading) -> SolvingResult:
        review_service = ReviewService(
            session_factory=self._session_factory,
            file_store=self._file_store,
            check_settings=review_check_settings_from_app_settings(self._settings),
        )
        checked = await review_service.find_issues_before_review(reading)
        request = SolvingRequest(
            job_id=reading.job_id,
            score=checked.score,
            open_issues=checked.open_issues,
            page_images={
                page_number: self._file_store.load_page_image(image_hash=image_hash)
                for page_number, image_hash in checked.page_image_hashes.items()
            },
            budget=JobTokenBudget(
                job=self._load_job(reading.job_id),
                session_factory=self._session_factory,
                model_limit=ModelTokenLimit(
                    model=self._settings.transcription_model,
                    token_limit=self._settings.sheet_token_limit,
                ),
            ),
        )
        solver = AiSolver(
            client=self._llm_client,
            settings=ai_solving_settings_from_app_settings(settings=self._settings),
        )
        return await solver.solve(request)

    def _mark_job_failed(self, *, job_id: JobId, failure_reason: JobFailureReason) -> None:
        """Fail the job with `failure_reason` in a fresh transaction."""
        with self._session_factory() as session:
            JobRepository(session=session).mark_job_failed(
                job_id=job_id, failure_reason=failure_reason
            )
            session.commit()

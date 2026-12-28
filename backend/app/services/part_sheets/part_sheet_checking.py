"""Check a matched part sheet against the score in the worker: the AI judges what differs.

Where the AI is sure, the review shows the score corrected; the other differences stay cases.
The answers are stored like those of a first reading. A check never changes the job or its
score versions: if it fails, the review keeps the differences as they are.
"""

import asyncio
import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings
from app.domain.jobs.content_hash import ContentHash
from app.domain.jobs.job import JobState
from app.domain.jobs.part_sheet import PartSheet, PartSheetKey
from app.domain.review.ai_solving.resolutions import Resolution
from app.domain.review.model.issue_id import IssueId, parts_of_issue_id
from app.domain.review.model.recorded_decisions import decided_issue_ids
from app.llm.calls.client import LlmClient
from app.services.reading.arrangement.job_transcription_progress import (
    ModelTokenLimit,
    OwnLimitTokenBudget,
)
from app.services.review.ai_solving import (
    AiSolver,
    SheetPictures,
    SolvingRequest,
    SolvingResult,
    ai_solving_settings_from_app_settings,
)
from app.services.review.review_service import (
    ReviewService,
    review_check_settings_from_app_settings,
)
from app.storage.engine.file_store import FileStore
from app.storage.repositories.ai_resolution_repository import AiResolutionRepository
from app.storage.repositories.job_repository import JobRepository
from app.storage.repositories.part_sheet_repository import PartSheetRepository
from app.storage.repositories.review_decision_repository import ReviewDecisionRepository

logger = logging.getLogger(__name__)

JOB_STATES_KEEPING_A_CHECK = frozenset({JobState.READY_FOR_REVIEW, JobState.RETRYING_PAGE})
"""A check that ends after the review was finished must not change what is exported."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PartSheetCheckerDependencies:
    """What checking a part sheet needs to reach the database, the files and the AI.

    Attributes:
        session_factory: Opens database sessions.
        file_store: Loads the page images of the score and the sheet.
        settings: The AI solving settings and the token limit of one check.
        llm_client: Judges the bars.
        event_loop_runner: Runs the AI calls on the worker's one event loop.
    """

    session_factory: sessionmaker[Session]
    file_store: FileStore
    settings: AppSettings
    llm_client: LlmClient
    event_loop_runner: asyncio.Runner


class PartSheetChecker:
    """Runs claimed part sheet checks, one at a time, for the worker."""

    def __init__(self, *, dependencies: PartSheetCheckerDependencies) -> None:
        """Use the given database, file store, settings and AI client."""
        self._session_factory = dependencies.session_factory
        self._file_store = dependencies.file_store
        self._settings = dependencies.settings
        self._llm_client = dependencies.llm_client
        self._event_loop_runner = dependencies.event_loop_runner

    def run_claimed_check(self, part_sheet: PartSheet) -> None:
        """Judge what differs between the sheet and the score, and store the answers.

        Args:
            part_sheet: The sheet whose check the worker moved to `checking`.
        """
        logger.info("Job %s part sheet %d is checked", part_sheet.job_id, part_sheet.source_number)
        try:
            solving = self._event_loop_runner.run(self._solved(part_sheet))
        # Any error here is a bug or a broken file; catching everything keeps the worker alive.
        # Only the error type is logged: messages may contain sheet contents.
        except Exception as error:  # noqa: BLE001 - see the comment above
            logger.error(
                "Job %s part sheet %d not checked: %s",
                part_sheet.job_id,
                part_sheet.source_number,
                type(error).__name__,
            )
            solving = SolvingResult()
        self._store(part_sheet=part_sheet, solving=solving)

    async def _solved(self, part_sheet: PartSheet) -> SolvingResult:
        key = PartSheetKey(job_id=part_sheet.job_id, source_number=part_sheet.source_number)
        with self._session_factory() as session:
            doubts = self._review_service().part_sheet_doubts(session=session, key=key)
            if doubts is None or not doubts.open_issues:
                return SolvingResult()
            sheet_image_hashes = PartSheetRepository(session=session).list_page_image_hashes(key)
        request = SolvingRequest(
            job_id=key.job_id,
            score=doubts.score,
            open_issues=doubts.open_issues,
            page_images={
                page_number: self._load_image(image_hash)
                for page_number, image_hash in doubts.page_image_hashes.items()
            },
            # Each check gets the limit of a whole sheet of its own and counts on the job.
            budget=OwnLimitTokenBudget(
                job_id=key.job_id,
                session_factory=self._session_factory,
                model_limit=ModelTokenLimit(
                    model=self._settings.transcription_model,
                    token_limit=self._settings.sheet_token_limit,
                ),
            ),
            sheet=SheetPictures(
                source_number=key.source_number,
                score=doubts.sheet.sheet_score,
                page_images={
                    page_number: self._load_image(ContentHash(sha256_hex=sha256_hex))
                    for page_number, sha256_hex in enumerate(sheet_image_hashes, start=1)
                },
            ),
        )
        solver = AiSolver(
            client=self._llm_client,
            settings=ai_solving_settings_from_app_settings(settings=self._settings),
        )
        return await solver.solve(request)

    def _review_service(self) -> ReviewService:
        return ReviewService(
            session_factory=self._session_factory,
            file_store=self._file_store,
            check_settings=review_check_settings_from_app_settings(self._settings),
        )

    def _load_image(self, image_hash: ContentHash) -> bytes:
        return self._file_store.load_page_image(image_hash=image_hash)

    def _store(self, *, part_sheet: PartSheet, solving: SolvingResult) -> None:
        """End the check and keep its answers, unless they no longer apply."""
        with self._session_factory() as session:
            # A write first, so the sheet and the job cannot change until the commit.
            still_applies = PartSheetRepository(session=session).finish_check(part_sheet)
            if still_applies and solving.calls:
                self._keep_answers(session=session, part_sheet=part_sheet, solving=solving)
            session.commit()

    def _keep_answers(
        self, *, session: Session, part_sheet: PartSheet, solving: SolvingResult
    ) -> None:
        job = JobRepository(session=session).get_job(part_sheet.job_id)
        if job.state not in JOB_STATES_KEEPING_A_CHECK:
            return
        AiResolutionRepository(session=session).add_resolutions(
            job_id=part_sheet.job_id,
            resolutions=self._still_open(session=session, part_sheet=part_sheet, solving=solving),
            calls=solving.calls,
        )

    def _still_open(
        self, *, session: Session, part_sheet: PartSheet, solving: SolvingResult
    ) -> tuple[Resolution, ...]:
        """Leave out what the user decided on while the AI was asked."""
        key = PartSheetKey(job_id=part_sheet.job_id, source_number=part_sheet.source_number)
        doubts = self._review_service().part_sheet_doubts(session=session, key=key)
        issues = () if doubts is None else doubts.open_issues
        open_ids = frozenset(issue.issue_id for issue in issues)
        decisions = ReviewDecisionRepository(session=session).list_decisions(part_sheet.job_id)
        decided_subjects = frozenset(
            parts_of_issue_id(issue_id).subject for issue_id in decided_issue_ids(decisions)
        )
        user_choices = _UserChoices(open_issue_ids=open_ids, decided_subjects=decided_subjects)
        return _resolutions_that_still_apply(
            resolutions=solving.resolutions, user_choices=user_choices
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class _UserChoices:
    """What is left open, and what the user decided on."""

    open_issue_ids: frozenset[IssueId]
    decided_subjects: frozenset[str]


def _resolutions_that_still_apply(
    *, resolutions: tuple[Resolution, ...], user_choices: _UserChoices
) -> tuple[Resolution, ...]:
    """An answer counts while its difference is open.

    A note asked about again has no difference of its own. It was changed to fit the other
    changes, so it goes when the user rejected one of them.
    """
    is_one_taken_back = any(
        resolution.issue_id is not None and resolution.issue_id not in user_choices.open_issue_ids
        for resolution in resolutions
    )
    kept: list[Resolution] = []
    for resolution in resolutions:
        is_asked_again = resolution.issue_id is None
        is_undecided = resolution.element_id not in user_choices.decided_subjects
        is_still_open = resolution.issue_id in user_choices.open_issue_ids
        if is_still_open or (is_asked_again and is_undecided and not is_one_taken_back):
            kept.append(resolution)
    return tuple(kept)

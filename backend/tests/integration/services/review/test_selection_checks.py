"""A check of selected bars proposes changes, which the user accepts or rejects."""

import asyncio
import json
from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import override

import numpy as np
import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings
from app.domain.jobs.content_hash import content_hash_of_bytes
from app.domain.jobs.job import Job, JobId, JobStateConflictError
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION, ScoreVersion
from app.domain.proposals.selection import BarSelection
from app.domain.review.corrections.user_correction import NoteCorrection, SubmittedCorrection
from app.domain.score.basics.duration import Duration, NoteValue
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from app.llm.calls.client import LlmRequest, LlmResponse
from app.services.checking.check_settings import review_check_settings_from_app_settings
from app.services.review.note_corrections import NoteCorrectionService, UndoRequest
from app.services.review.proposal_review import ProposalAnswer, ProposalList, ProposalService
from app.services.review.review_service import ReviewService, ReviewState
from app.services.review.selection_checks import (
    CheckProgress,
    CheckRequest,
    CheckState,
    SelectionCheckDependencies,
    SelectionCheckService,
)
from app.storage.engine.database import create_database_engine, create_session_factory
from app.storage.engine.file_store import FileStore
from app.storage.repositories.page_repository import PageKey
from tests.integration.api.stored_jobs import StoredJobs
from tests.support.sample_scores import score_with_a_tie_into_a_rest
from tests.support.scripted_llm_client import SCRIPTED_USAGE, ScriptedLlmClient
from tests.unit.imaging.synthetic_pages import png_of

FIRST_BAR = BarSelection(measure_indices=frozenset({0}), part_ids=frozenset())


@pytest.fixture
def session_factory(app_settings: AppSettings) -> Iterator[sessionmaker[Session]]:
    engine = create_database_engine(app_settings.database_url)
    yield create_session_factory(engine)
    engine.dispose()


def _take_the_fix_answer() -> LlmResponse:
    verdict = {"doubt": 1, "choice": "fix", "fix_number": 1, "pitch": None, "certainty": "sure"}
    return LlmResponse(output_text=json.dumps({"verdicts": [verdict]}), usage=SCRIPTED_USAGE)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Piece:
    """A job under review with one tie the checks doubt, and the services around it."""

    job: Job
    client: ScriptedLlmClient
    checks: SelectionCheckService
    proposals: ProposalService
    review_service: ReviewService

    def check(self, selection: BarSelection = FIRST_BAR) -> CheckProgress | None:
        """Start a check and wait until it has ended."""

        async def start_and_wait() -> CheckProgress | None:
            await self.checks.start(CheckRequest(job_id=self.job.id, selection=selection))
            await asyncio.gather(*(asyncio.all_tasks() - {asyncio.current_task()}))
            return self.checks.progress(self.job.id)

        return asyncio.run(start_and_wait())

    def proposal_list(self) -> ProposalList:
        return self.proposals.list_proposals(self.job.id)

    def review_state(self) -> ReviewState:
        return asyncio.run(self.review_service.get_review_state(self.job.id))


def _blank_page() -> bytes:
    return png_of(np.full((400, 300), 255, dtype=np.uint8))


def _checks_with(
    *,
    piece_parts: tuple[sessionmaker[Session], ReviewService],
    settings: AppSettings,
    client: ScriptedLlmClient,
) -> SelectionCheckService:
    session_factory, review_service = piece_parts
    return SelectionCheckService(
        dependencies=SelectionCheckDependencies(
            session_factory=session_factory,
            review_service=review_service,
            settings=settings,
            llm_client=client,
        )
    )


def _piece(*, app_settings: AppSettings, session_factory: sessionmaker[Session]) -> _Piece:
    settings = app_settings.model_copy(update={"review_ai_solving_enabled": True})
    file_store = FileStore(data_directory=settings.data_directory)
    stored_jobs = StoredJobs(session_factory=session_factory, file_store=file_store)
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    stored_jobs.replace_page_image(
        page=PageKey(job_id=job.id, page_number=1), png_bytes=_blank_page()
    )
    review_service = ReviewService(
        session_factory=session_factory,
        file_store=file_store,
        check_settings=review_check_settings_from_app_settings(settings),
    )
    client = ScriptedLlmClient(then=_take_the_fix_answer())
    checks = _checks_with(
        piece_parts=(session_factory, review_service), settings=settings, client=client
    )
    return _Piece(
        job=job,
        client=client,
        checks=checks,
        proposals=ProposalService(session_factory=session_factory),
        review_service=review_service,
    )


@pytest.fixture
def piece(app_settings: AppSettings, session_factory: sessionmaker[Session]) -> _Piece:
    return _piece(app_settings=app_settings, session_factory=session_factory)


def _correction_to_d(job_id: JobId) -> SubmittedCorrection:
    quarter = Duration(note_value=NoteValue.QUARTER)
    seen = NoteReading(
        pitch=Pitch(step=Step.C, alteration=0, octave=4), duration=quarter, tied_to_next=True
    )
    replacement = replace(seen, pitch=Pitch(step=Step.D, alteration=0, octave=4))
    correction = NoteCorrection(
        element_id=ElementId("P1-pg1-m1-v1-e1"), expected=seen, replacement=replacement
    )
    return SubmittedCorrection(
        job_id=job_id, correction=correction, seen_score_version=FIRST_SCORE_VERSION
    )


def _answer_to_the_only_proposal(piece: _Piece) -> ProposalAnswer:
    (proposal,) = piece.proposal_list().open_proposals
    return ProposalAnswer(
        job_id=piece.job.id, proposal_ids=frozenset({proposal.stored.proposal_id})
    )


def test_a_check_proposes_a_change_and_leaves_the_score_alone(piece: _Piece) -> None:
    progress = piece.check()

    (proposal,) = piece.proposal_list().open_proposals
    assert progress == CheckProgress(state=CheckState.FINISHED, bar_count=1, judged_count=1)
    assert proposal.change.before != proposal.change.after
    assert piece.review_state().score_version == 1


def test_an_accepted_proposal_changes_the_score(piece: _Piece) -> None:
    piece.check()

    piece.proposals.accept(_answer_to_the_only_proposal(piece))

    assert piece.review_state().score_version == 2
    assert piece.proposal_list().open_proposals == ()


def test_a_rejected_proposal_is_not_made_again(piece: _Piece) -> None:
    piece.check()
    piece.proposals.reject(_answer_to_the_only_proposal(piece))

    piece.check()

    assert piece.proposal_list().open_proposals == ()
    assert piece.review_state().score_version == 1


def test_a_proposal_for_a_bar_the_user_changed_meanwhile_is_dropped(
    piece: _Piece, session_factory: sessionmaker[Session]
) -> None:
    piece.check()
    NoteCorrectionService(session_factory=session_factory).correct(_correction_to_d(piece.job.id))

    proposals = piece.proposal_list()

    assert (proposals.open_proposals, proposals.dropped_count) == ((), 1)


def test_an_accepted_proposal_can_be_undone(
    piece: _Piece, session_factory: sessionmaker[Session]
) -> None:
    piece.check()
    piece.proposals.accept(_answer_to_the_only_proposal(piece))

    undo = UndoRequest(job_id=piece.job.id, seen_score_version=ScoreVersion(2))
    NoteCorrectionService(session_factory=session_factory).undo_last(undo)

    assert piece.review_state().score_version == 3


@dataclass(kw_only=True)
class _HangingLlmClient(ScriptedLlmClient):
    """Never answers, like a provider that is very slow."""

    @override
    async def complete(self, *, request: LlmRequest) -> LlmResponse:
        self.requests.append(request)
        return await asyncio.get_running_loop().create_future()


def test_a_cancelled_check_says_so(
    app_settings: AppSettings, session_factory: sessionmaker[Session]
) -> None:
    piece = _piece(app_settings=app_settings, session_factory=session_factory)
    settings = app_settings.model_copy(update={"review_ai_solving_enabled": True})
    checks = _checks_with(
        piece_parts=(session_factory, piece.review_service),
        settings=settings,
        client=_HangingLlmClient(),
    )

    async def start_and_cancel() -> CheckProgress | None:
        await checks.start(CheckRequest(job_id=piece.job.id, selection=FIRST_BAR))
        checks.cancel(piece.job.id)
        return checks.progress(piece.job.id)

    progress = asyncio.run(start_and_cancel())

    assert progress == CheckProgress(state=CheckState.CANCELLED, bar_count=1)
    assert piece.proposal_list().open_proposals == ()


def test_a_check_that_cannot_read_a_page_ends_as_failed(
    piece: _Piece, app_settings: AppSettings
) -> None:
    FileStore(data_directory=app_settings.data_directory).delete_page_image(
        image_hash=content_hash_of_bytes(_blank_page())
    )

    progress = piece.check()

    assert progress == CheckProgress(state=CheckState.FAILED, bar_count=1)


def test_bars_and_parts_outside_the_selection_are_not_judged(piece: _Piece) -> None:
    other_part = BarSelection(measure_indices=frozenset({0}), part_ids=frozenset({ElementId("P2")}))

    progress = piece.check(other_part)

    assert progress == CheckProgress(state=CheckState.FINISHED, bar_count=0)
    assert piece.client.requests == []


def test_a_check_needs_the_ai_to_be_switched_on(
    piece: _Piece, app_settings: AppSettings, session_factory: sessionmaker[Session]
) -> None:
    switched_off = _checks_with(
        piece_parts=(session_factory, piece.review_service),
        settings=app_settings,
        client=piece.client,
    )
    request = CheckRequest(job_id=JobId(piece.job.id), selection=FIRST_BAR)

    with pytest.raises(JobStateConflictError):
        asyncio.run(switched_off.start(request))
    assert piece.client.requests == []

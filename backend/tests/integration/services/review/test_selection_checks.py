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
from app.domain.jobs.part_sheet import PartSheetKey
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION, ScoreVersion
from app.domain.proposals.selection import BarSelection
from app.domain.review.corrections.user.user_correction import NoteCorrection, SubmittedCorrection
from app.domain.score.basics.duration import Duration, NoteValue
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import FIRST_PART_SHEET_SOURCE_NUMBER, NoteReading
from app.domain.score.model.events import Note, Rest
from app.domain.score.model.score import Score
from app.llm.calls.client import LlmRequest, LlmResponse
from app.llm.review.stage import PART_SHEET_REVIEW_PROMPT_VERSION, TOLD_REVIEW_PROMPT_VERSION
from app.services.checking.check_settings import review_check_settings_from_app_settings
from app.services.review.bars_to_judge import CheckRequest, SheetComparison, UserFact
from app.services.review.note_corrections import NoteCorrectionService, UndoRequest
from app.services.review.proposal_review import ProposalAnswer, ProposalList, ProposalService
from app.services.review.review_service import ReviewService, ReviewState
from app.services.review.selection_checks import (
    CheckProgress,
    CheckState,
    SelectionCheckDependencies,
    SelectionCheckService,
)
from app.storage.engine.database import create_database_engine, create_session_factory
from app.storage.engine.file_store import FileStore
from app.storage.repositories.page_repository import PageKey
from app.storage.repositories.part_sheet_repository import NewPartSheet, PartSheetRepository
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
        return self._run(CheckRequest(job_id=self.job.id, selection=selection))

    def compare(self, sheet_source_number: int) -> CheckProgress | None:
        """Compare the first bar with a part sheet and wait until that has ended."""
        request = CheckRequest(
            job_id=self.job.id,
            selection=FIRST_BAR,
            basis=SheetComparison(source_number=sheet_source_number),
        )
        return self._run(request)

    def tell(self, fact: UserFact) -> CheckProgress | None:
        """Tell the AI something about the first bar and wait until it has answered."""
        return self._run(CheckRequest(job_id=self.job.id, selection=FIRST_BAR, basis=fact))

    def _run(self, request: CheckRequest) -> CheckProgress | None:
        async def start_and_wait() -> CheckProgress | None:
            await self.checks.start(request)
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
            file_store=FileStore(data_directory=settings.data_directory),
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


def _sheet_reading_a_d() -> Score:
    """The piece's bar as the first part sheet has it: a D4 where the score has a C4."""
    (part,) = score_with_a_tie_into_a_rest().parts
    (measure,) = part.measures
    (voice,) = measure.voices
    tied_note, rest = voice.events
    assert isinstance(tied_note, Note)
    assert isinstance(rest, Rest)
    on_the_sheet = replace(measure.provenance, source_number=FIRST_PART_SHEET_SOURCE_NUMBER)
    d_note = replace(
        tied_note, pitch=Pitch(step=Step.D, alteration=0, octave=4), provenance=on_the_sheet
    )
    d_voice = replace(voice, events=(d_note, replace(rest, provenance=on_the_sheet)))
    d_measure = replace(measure, voices=(d_voice,), provenance=on_the_sheet)
    return Score(parts=(replace(part, measures=(d_measure,)),))


def _add_matched_part_sheet(
    *, piece: _Piece, app_settings: AppSettings, session_factory: sessionmaker[Session]
) -> int:
    file_store = FileStore(data_directory=app_settings.data_directory)
    image_hash = file_store.save_page_image(png_bytes=_blank_page())
    with session_factory() as session:
        repository = PartSheetRepository(session=session)
        part_sheet = repository.add_part_sheet(
            NewPartSheet(job_id=piece.job.id, upload_file_name="melody.pdf", pdf_sha256="b" * 64)
        )
        key = PartSheetKey(job_id=piece.job.id, source_number=part_sheet.source_number)
        repository.claim_oldest_uploaded()
        repository.save_page_images(key=key, image_hashes=[image_hash.sha256_hex])
        repository.save_read_score(key=key, score=_sheet_reading_a_d())
        repository.set_matched_part(key=key, part_id=ElementId("P1"))
        session.commit()
    return part_sheet.source_number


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


def test_a_comparison_proposes_what_the_part_sheet_reads(
    piece: _Piece, app_settings: AppSettings, session_factory: sessionmaker[Session]
) -> None:
    source_number = _add_matched_part_sheet(
        piece=piece, app_settings=app_settings, session_factory=session_factory
    )

    progress = piece.compare(source_number)

    assert progress == CheckProgress(state=CheckState.FINISHED, bar_count=1, judged_count=1)
    (proposal,) = piece.proposal_list().open_proposals
    assert proposal.change.after != proposal.change.before
    (request,) = piece.client.requests
    assert request.prompt_version == PART_SHEET_REVIEW_PROMPT_VERSION


def test_a_comparison_needs_a_sheet_matched_to_a_part(piece: _Piece) -> None:
    with pytest.raises(JobStateConflictError, match="Choose which part"):
        piece.compare(2)


def test_a_told_fact_is_put_to_the_ai_with_every_note_of_the_bar(piece: _Piece) -> None:
    progress = piece.tell(UserFact(statement="The key here is D major."))

    assert progress is not None
    assert progress.bar_count == 1
    (request, *_) = piece.client.requests
    assert request.prompt_version == TOLD_REVIEW_PROMPT_VERSION
    assert request.input_text is not None
    assert "The key here is D major." in request.input_text


def test_bars_said_to_repeat_missing_bars_are_refused(piece: _Piece) -> None:
    fact = UserFact(statement="The same again.", same_as_bar_index=7)

    with pytest.raises(JobStateConflictError, match="after the last bar"):
        piece.tell(fact)


def test_what_the_ai_answers_about_a_told_fact_becomes_a_proposal(piece: _Piece) -> None:
    verdict = {"doubt": 1, "choice": "pitch", "fix_number": None, "pitch": "D4"}
    answer = {"verdicts": [{**verdict, "certainty": "likely"}]}
    piece.client.then = LlmResponse(output_text=json.dumps(answer), usage=SCRIPTED_USAGE)

    piece.tell(UserFact(statement="The key here is D major."))

    (proposal,) = piece.proposal_list().open_proposals
    assert proposal.change.after != proposal.change.before

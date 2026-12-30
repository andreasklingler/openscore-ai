"""The worker lets the AI judge what a matched part sheet says differently from the score."""

import asyncio
import json
from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from PIL import ImageDraw
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings
from app.domain.jobs.job import Job
from app.domain.jobs.part_sheet import PartSheetCheckState, PartSheetKey
from app.domain.review.ai_solving.applying import AI_SOLVED_CHECK_NAME
from app.domain.review.model.edits.note_edit_types import ReplaceEvent
from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.review.model.records.decisions import DecisionKind, ReviewDecision
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.model.events import Note
from app.llm.calls.client import LlmResponse
from app.llm.calls.errors import LlmRefusalError
from app.services.checking.check_settings import review_check_settings_from_app_settings
from app.services.part_sheets.part_sheet_service import (
    PartChoice,
    PartSheetService,
    PartSheetUpload,
)
from app.services.review.measured_answers import ScoredPages
from app.services.review.review_service import IssueDecision, ReviewService, ReviewState
from app.services.worker.worker import JobWorker, WorkerDependencies
from app.storage.engine.database import create_database_engine, create_session_factory
from app.storage.engine.file_store import FileStore
from app.storage.repositories.ai_resolution_repository import AiResolutionRepository
from app.storage.repositories.part_sheet_repository import PartSheetRepository
from tests.integration.services.worker.test_worker import upload_job
from tests.support.sample_pdfs import blank_page, pdf_from_pages, pdf_with_ink_pages
from tests.support.scripted_llm_client import SCRIPTED_USAGE, ScriptedLlmClient, ScriptedOutcome
from tests.unit.llm.transcription.sample_outputs import sample_note_output
from tests.unit.llm.transcription.sample_voiced_outputs import (
    sample_one_voice_measure_output,
    sample_voiced_page_output,
)

NOTE_CHECK = "part_sheet_note"


@pytest.fixture
def session_factory(app_settings: AppSettings) -> Iterator[sessionmaker[Session]]:
    engine = create_database_engine(app_settings.database_url)
    yield create_session_factory(engine)
    engine.dispose()


@pytest.fixture(autouse=True)
def page_measuring_the_sheet_note(monkeypatch: pytest.MonkeyPatch) -> None:
    """The blank test page has no note head; measure the score's note as the sheet reads it."""
    monkeypatch.setattr(
        "app.services.review.measured_answers._note_head_issues", _issues_measuring_a_d
    )


def _issues_measuring_a_d(**arguments: object) -> tuple[ReviewIssue, ...]:
    pages = arguments["pages"]
    assert isinstance(pages, ScoredPages)
    note = pages.score.parts[0].measures[0].voices[0].events[0]
    assert isinstance(note, Note)
    reading = NoteReading(
        pitch=Pitch(step=Step.D, alteration=0, octave=4),
        duration=note.duration,
        tied_to_next=note.tied_to_next,
    )
    fix = SuggestedFix(
        description="Change to D4",
        edits=(ReplaceEvent(element_id=note.element_id, replacement=reading),),
    )
    issue_id = issue_id_for_element(
        check_name="note_head_position", target_id=note.element_id, finding_key="position"
    )
    return (
        ReviewIssue(
            issue_id=issue_id,
            check_name="note_head_position",
            level=IssueLevel.ELEMENT,
            target_id=note.element_id,
            message="Measured as D4.",
            suggested_action=fix,
        ),
    )


def _page_with_another_note() -> LlmResponse:
    """The score's one note reads F#4; the part sheet's reads D4."""
    note = {**sample_note_output(), "pitch": "D4"}
    measure = sample_one_voice_measure_output(events=[note])
    page = sample_voiced_page_output(measures=[measure])
    return LlmResponse(output_text=json.dumps(page), usage=SCRIPTED_USAGE)


def _sheet_pdf() -> bytes:
    """A page unlike the score's, so its reading is not taken from the stored one."""
    page = blank_page()
    ImageDraw.Draw(page).rectangle(xy=(100, 500, 300, 600), fill=0)
    return pdf_from_pages(pages=[page])


def _verdict(*, choice: str, certainty: str) -> LlmResponse:
    verdict = {
        "doubt": 1,
        "choice": choice,
        "fix_number": 1 if choice == "fix" else None,
        "pitch": None,
        "certainty": certainty,
    }
    return LlmResponse(output_text=json.dumps({"verdicts": [verdict]}), usage=SCRIPTED_USAGE)


@dataclass(frozen=True, slots=True, kw_only=True)
class _App:
    """The worker and services of one app, with solving on."""

    settings: AppSettings
    session_factory: sessionmaker[Session]
    client: ScriptedLlmClient
    worker: JobWorker
    part_sheets: PartSheetService
    review: ReviewService


@pytest.fixture
def app(
    app_settings: AppSettings,
    session_factory: sessionmaker[Session],
    event_loop_runner: asyncio.Runner,
) -> _App:
    settings = app_settings.model_copy(
        update={"review_ai_solving_enabled": True, "transcription_retry_base_delay_seconds": 0.0}
    )
    file_store = FileStore(data_directory=settings.data_directory)
    client = ScriptedLlmClient()
    dependencies = WorkerDependencies(
        session_factory=session_factory,
        file_store=file_store,
        settings=settings,
        llm_client=client,
        event_loop_runner=event_loop_runner,
    )
    return _App(
        settings=settings,
        session_factory=session_factory,
        client=client,
        worker=JobWorker(dependencies=dependencies),
        part_sheets=PartSheetService(
            session_factory=session_factory, file_store=file_store, settings=settings
        ),
        review=ReviewService(
            session_factory=session_factory,
            file_store=file_store,
            check_settings=review_check_settings_from_app_settings(settings),
        ),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _MatchedSheet:
    job: Job
    key: PartSheetKey
    part_id: ElementId


def _matched_sheet(app: _App) -> _MatchedSheet:
    file_store = FileStore(data_directory=app.settings.data_directory)
    job = upload_job(
        session_factory=app.session_factory,
        file_store=file_store,
        pdf_bytes=pdf_with_ink_pages(page_count=1),
    )
    app.worker.run_next_job()
    upload = PartSheetUpload(file_name="soprano.pdf", content=_sheet_pdf())
    sheet = app.part_sheets.add_part_sheet(job_id=job.id, upload=upload)
    app.client.then = _page_with_another_note()
    app.worker.run_next_part_sheet()
    key = PartSheetKey(job_id=job.id, source_number=sheet.source_number)
    part_id = app.part_sheets.overview(job.id).score_parts[0].part_id
    app.part_sheets.choose_part(PartChoice(key=key, part_id=part_id))
    return _MatchedSheet(job=job, key=key, part_id=part_id)


def _check(*, app: _App, answer: ScriptedOutcome) -> bool:
    app.client.then = answer
    return app.worker.run_next_part_sheet_check()


def _state(*, app: _App, matched: _MatchedSheet) -> ReviewState:
    return asyncio.run(app.review.get_review_state(matched.job.id))


def _issues(state: ReviewState, *, check_name: str) -> list[str]:
    return [
        issue.message
        for issue in state.open_issues
        if issue.check_name == check_name and not issue.is_handled_automatically
    ]


def _check_state(*, app: _App, matched: _MatchedSheet) -> PartSheetCheckState | None:
    with app.session_factory() as session:
        return PartSheetRepository(session=session).get_part_sheet(matched.key).check_state


def test_a_difference_the_ai_is_sure_of_is_corrected_and_not_asked(app: _App) -> None:
    matched = _matched_sheet(app)
    before = _state(app=app, matched=matched)

    has_checked = _check(app=app, answer=_verdict(choice="fix", certainty="sure"))

    after = _state(app=app, matched=matched)
    corrections = [issue for issue in after.open_issues if issue.check_name == AI_SOLVED_CHECK_NAME]
    assert has_checked
    assert (before.is_checking_part_sheets, after.is_checking_part_sheets) == (True, False)
    assert _issues(before, check_name=NOTE_CHECK)
    assert not _issues(after, check_name=NOTE_CHECK)
    assert [issue.is_handled_automatically for issue in corrections] == [True]
    assert app.client.requests[-1].prompt_version == "review/part_sheet_v1"


def test_a_score_the_ai_confirms_closes_the_difference(app: _App) -> None:
    matched = _matched_sheet(app)

    _check(app=app, answer=_verdict(choice="as_read", certainty="sure"))

    assert not _issues(_state(app=app, matched=matched), check_name=NOTE_CHECK)


@pytest.mark.parametrize("certainty", ["likely", "unsure"])
def test_a_difference_the_ai_is_not_sure_of_stays_a_case(app: _App, certainty: str) -> None:
    matched = _matched_sheet(app)
    before = _state(app=app, matched=matched)

    _check(app=app, answer=_verdict(choice="fix", certainty=certainty))

    after = _state(app=app, matched=matched)
    assert _issues(after, check_name=NOTE_CHECK) == _issues(before, check_name=NOTE_CHECK)
    assert after.score == before.score


def test_a_failed_call_ends_the_check_and_keeps_the_difference(app: _App) -> None:
    matched = _matched_sheet(app)

    _check(app=app, answer=LlmRefusalError(message="No.", usage=SCRIPTED_USAGE))

    assert _check_state(app=app, matched=matched) is None
    assert _issues(_state(app=app, matched=matched), check_name=NOTE_CHECK)


def test_taking_the_match_back_forgets_what_the_ai_settled(app: _App) -> None:
    matched = _matched_sheet(app)
    _check(app=app, answer=_verdict(choice="fix", certainty="sure"))

    app.part_sheets.choose_part(PartChoice(key=matched.key, part_id=None))

    with app.session_factory() as session:
        assert AiResolutionRepository(session=session).list_resolutions(matched.job.id) == ()
    assert _check_state(app=app, matched=matched) is None


def test_a_check_that_keeps_crashing_the_worker_is_dropped(app: _App) -> None:
    matched = _matched_sheet(app)

    for _crash in range(3):
        with app.session_factory() as session:
            PartSheetRepository(session=session).claim_oldest_waiting_check()
            session.commit()
        app.worker.recover_interrupted_jobs()

    assert _check_state(app=app, matched=matched) is None


def _keep_or_undo(*, app: _App, matched: _MatchedSheet, check_name: str) -> ReviewState:
    """Keep a difference to the sheet; take back a correction."""
    state = _state(app=app, matched=matched)
    issue = next(issue for issue in state.open_issues if issue.check_name == check_name)
    fix_index = issue.undo_fix_index()
    kind = DecisionKind.KEEP if fix_index is None else DecisionKind.ACCEPT
    decision = ReviewDecision(issue_id=issue.issue_id, kind=kind, fix_index=fix_index or 0)
    issue_decision = IssueDecision(
        job_id=matched.job.id, decision=decision, seen_score_version=state.score_version
    )
    return asyncio.run(app.review.decide_issue(issue_decision))


def test_a_difference_the_user_kept_is_not_judged(app: _App) -> None:
    matched = _matched_sheet(app)
    _keep_or_undo(app=app, matched=matched, check_name=NOTE_CHECK)
    calls_before = len(app.client.requests)

    _check(app=app, answer=_verdict(choice="fix", certainty="sure"))

    assert len(app.client.requests) == calls_before


def test_a_correction_the_user_undid_is_not_made_again(app: _App) -> None:
    matched = _matched_sheet(app)
    before = _state(app=app, matched=matched)
    _check(app=app, answer=_verdict(choice="fix", certainty="sure"))
    _keep_or_undo(app=app, matched=matched, check_name=AI_SOLVED_CHECK_NAME)
    app.part_sheets.choose_part(PartChoice(key=matched.key, part_id=None))
    app.part_sheets.choose_part(PartChoice(key=matched.key, part_id=matched.part_id))

    _check(app=app, answer=_verdict(choice="fix", certainty="sure"))

    after = _state(app=app, matched=matched)
    assert [note.pitch for note in _notes(after)] == [note.pitch for note in _notes(before)]


def _notes(state: ReviewState) -> list[Note]:
    return [
        event
        for measure in state.score.parts[0].measures
        for voice in measure.voices
        for event in voice.events
        if isinstance(event, Note)
    ]

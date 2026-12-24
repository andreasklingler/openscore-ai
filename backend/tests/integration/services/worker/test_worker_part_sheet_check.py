"""The worker lets the AI judge what a matched part sheet says differently from the score."""

import asyncio
import json
from collections.abc import Iterator
from dataclasses import dataclass, replace

import pytest
from PIL import ImageDraw
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.job import (
    Job,
    JobState,
)
from app.domain.jobs.part_sheet import (
    PartSheetCheckState,
    PartSheetKey,
)
from app.domain.review.ai_solving.applying import (
    AI_SOLVED_CHECK_NAME,
)
from app.domain.review.model.decisions import (
    DecisionKind,
    ReviewDecision,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.model.events import (
    Note,
)
from app.llm.calls.client import (
    LlmResponse,
)
from app.llm.calls.errors import (
    LlmRefusalError,
)
from app.services.part_sheets.part_sheet_service import (
    PartChoice,
    PartSheetService,
    PartSheetUpload,
)
from app.services.review.review_service import (
    IssueDecision,
    ReviewService,
    ReviewState,
    review_check_settings_from_app_settings,
)
from app.services.worker.worker import (
    JobWorker,
    WorkerDependencies,
)
from app.storage.engine.database import (
    create_database_engine,
    create_session_factory,
)
from app.storage.engine.file_store import (
    FileStore,
)
from app.storage.repositories.ai_resolution_repository import (
    AiResolutionRepository,
)
from app.storage.repositories.part_sheet_repository import (
    PartSheetRepository,
)
from tests.integration.services.worker.test_worker import reload_job, upload_job
from tests.support.sample_pdfs import blank_page, pdf_from_pages, pdf_with_ink_pages
from tests.support.scripted_llm_client import (
    SCRIPTED_USAGE,
    ScriptedLlmClient,
    ScriptedOutcome,
)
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


def test_removing_the_sheet_forgets_what_the_ai_settled(app: _App) -> None:
    matched = _matched_sheet(app)
    _check(app=app, answer=_verdict(choice="fix", certainty="sure"))

    app.part_sheets.delete_part_sheet(matched.key)

    with app.session_factory() as session:
        assert AiResolutionRepository(session=session).list_resolutions(matched.job.id) == ()


def test_confirming_the_same_part_again_asks_for_no_new_check(app: _App) -> None:
    matched = _matched_sheet(app)
    _check(app=app, answer=_verdict(choice="fix", certainty="sure"))

    app.part_sheets.choose_part(PartChoice(key=matched.key, part_id=matched.part_id))

    assert _check_state(app=app, matched=matched) is None


def test_no_check_is_asked_for_while_solving_is_off(app: _App) -> None:
    switched_off = replace(
        app,
        part_sheets=PartSheetService(
            session_factory=app.session_factory,
            file_store=FileStore(data_directory=app.settings.data_directory),
            settings=app.settings.model_copy(update={"review_ai_solving_enabled": False}),
        ),
    )

    matched = _matched_sheet(switched_off)

    assert _check_state(app=app, matched=matched) is None
    assert not app.worker.run_next_part_sheet_check()


def test_finishing_the_review_drops_a_waiting_check(app: _App) -> None:
    matched = _matched_sheet(app)

    app.review.finish_review(matched.job.id)

    job = reload_job(session_factory=app.session_factory, job=matched.job)
    assert job.state is JobState.REVIEWED
    assert _check_state(app=app, matched=matched) is None


def test_a_check_interrupted_by_a_crash_waits_again(app: _App) -> None:
    matched = _matched_sheet(app)
    with app.session_factory() as session:
        PartSheetRepository(session=session).claim_oldest_waiting_check()
        session.commit()

    app.worker.recover_interrupted_jobs()

    assert _check_state(app=app, matched=matched) is PartSheetCheckState.WAITING


def test_a_check_that_keeps_crashing_the_worker_is_dropped(app: _App) -> None:
    matched = _matched_sheet(app)

    for _crash in range(3):
        with app.session_factory() as session:
            PartSheetRepository(session=session).claim_oldest_waiting_check()
            session.commit()
        app.worker.recover_interrupted_jobs()

    assert _check_state(app=app, matched=matched) is None


def test_the_latest_judgement_of_a_note_counts_first(app: _App) -> None:
    matched = _matched_sheet(app)
    _check(app=app, answer=_verdict(choice="fix", certainty="sure"))
    with app.session_factory() as session:
        repository = AiResolutionRepository(session=session)
        (first,) = repository.list_resolutions(matched.job.id)
        later = replace(first, sheet_source_number=None, edits=())

        repository.add_resolutions(job_id=matched.job.id, resolutions=(later,), calls=())

        assert repository.list_resolutions(matched.job.id) == (later, first)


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


def test_the_answers_change_the_revision_of_the_drawing(app: _App) -> None:
    matched = _matched_sheet(app)
    before = _state(app=app, matched=matched)

    _check(app=app, answer=_verdict(choice="fix", certainty="sure"))

    assert _state(app=app, matched=matched).ai_revision != before.ai_revision

"""The worker reads a queued page again, replays the accepted fixes and saves a new version."""

import asyncio
import json
from collections.abc import Iterator
from dataclasses import dataclass, replace

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.job import (
    Job,
    JobPage,
    JobState,
    PageFailureReason,
    PageStatus,
)
from app.domain.jobs.score_versions import (
    SavedScoreVersion,
    ScoreVersion,
    next_score_version,
)
from app.domain.review.corrections.pre_correction import (
    PreCorrection,
    pre_correct_bars,
)
from app.domain.review.handling.apply_fix import (
    apply_score_edit,
)
from app.domain.review.model.decisions import (
    DecisionKind,
)
from app.domain.review.model.edits import (
    RemoveTie,
    ScoreEdit,
    SetPrintedKeySignature,
)
from app.domain.review.model.issue_id import (
    IssueId,
)
from app.domain.review.model.recorded_decisions import (
    RecordedDecision,
)
from app.domain.review.rule_checks.basics.settings import (
    RuleCheckSettings,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.signatures import (
    KeySignature,
)
from app.domain.score.model.events import (
    notes_of_event,
)
from app.domain.score.model.score import (
    Score,
)
from app.domain.sheet.sheet_survey import (
    LyricsLanguage,
)
from app.llm.calls.client import (
    LlmClient,
    LlmResponse,
)
from app.llm.calls.errors import (
    LlmRefusalError,
    TransientLlmError,
)
from app.services.reading.sheet_arrangement import (
    SheetKnowledge,
)
from app.services.review.review_service import (
    ReviewCheckSettings,
    ReviewService,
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
from app.storage.repositories.job_repository import (
    JobRepository,
    NewJob,
)
from app.storage.repositories.page_repository import (
    PageRepository,
)
from app.storage.repositories.review_decision_repository import (
    ReviewDecisionRepository,
)
from app.storage.repositories.score_version_repository import (
    ScoreVersionRepository,
)
from tests.support.sample_pdfs import blank_page, page_with_ink_box, pdf_from_pages
from tests.support.scripted_llm_client import (
    SCRIPTED_TOKENS_PER_CALL,
    SCRIPTED_USAGE,
    ScriptedLlmClient,
)

READ_PAGE_NUMBER = 1
FAILED_PAGE_NUMBER = 2
FIRST_PAGE_MEASURE_ID = ElementId("P1-pg1-m1")
SECOND_PAGE_MEASURE_ID = ElementId("P1-pg2-m1")
PRINT_D_MAJOR = SetPrintedKeySignature(
    element_id=FIRST_PAGE_MEASURE_ID, key_signature=KeySignature(fifths=2)
)
# An event on a page the sheet does not have: the fix no longer fits after the retry.
REMOVE_A_TIE_THAT_IS_GONE = RemoveTie(element_id=ElementId("P1-pg9-m1-v1-e1"))


@dataclass(frozen=True, slots=True, kw_only=True)
class FixToAccept:
    """An issue and the edits of its suggested fix, as an accepted decision stores them."""

    issue_id: str
    edits: tuple[ScoreEdit, ...]


KEY_FIX_ON_PAGE_1 = FixToAccept(issue_id="key:page1", edits=(PRINT_D_MAJOR,))
FIX_OF_A_TIE_THAT_IS_GONE = FixToAccept(
    issue_id="tie_target:gone", edits=(REMOVE_A_TIE_THAT_IS_GONE,)
)


class SimulatedCrash(BaseException):
    """Stands for the worker process dying; not an `Exception`, so nothing catches it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RetryHarness:
    """A two-page job in review whose second page failed, and helpers to retry it."""

    dependencies: WorkerDependencies

    def worker(self, *, llm_client: LlmClient, settings: AppSettings | None = None) -> JobWorker:
        worker_settings = settings if settings is not None else self.dependencies.settings
        dependencies = replace(self.dependencies, llm_client=llm_client, settings=worker_settings)
        return JobWorker(dependencies=dependencies)

    def upload_job(self) -> Job:
        # Different images, so each page has its own stored result and its own AI call.
        pdf_bytes = pdf_from_pages(pages=[page_with_ink_box(), blank_page()])
        pdf_hash = self.dependencies.file_store.save_pdf(pdf_bytes=pdf_bytes)
        new_job = NewJob(upload_file_name="etude.pdf", pdf_sha256=pdf_hash.sha256_hex)
        with self.dependencies.session_factory() as session:
            job = JobRepository(session=session).create_job(new_job)
            session.commit()
        return job

    def job_in_review_with_a_failed_second_page(self) -> Job:
        job = self.upload_job()
        first_run_client = ScriptedLlmClient(outcomes=[ScriptedLlmClient().then, refusal()])
        self.worker(llm_client=first_run_client).run_next_job()
        return job

    def queue_retry_of_the_failed_page(self, job: Job) -> None:
        review_service = ReviewService(
            session_factory=self.dependencies.session_factory,
            file_store=self.dependencies.file_store,
            check_settings=ReviewCheckSettings(
                rule_checks=RuleCheckSettings(), note_head_check=None
            ),
        )
        review_service.queue_page_retry(job_id=job.id, page_number=FAILED_PAGE_NUMBER)

    def accept_fix(self, *, job: Job, fix: FixToAccept) -> None:
        """Save an accepted decision and the version it produced, as the review service does."""
        with self.dependencies.session_factory() as session:
            score_versions = ScoreVersionRepository(session=session)
            current_version = score_versions.get_current_version(job.id)
            fixed_score = current_version.score
            for edit in fix.edits:
                fixed_score = apply_score_edit(score=fixed_score, edit=edit)
            score_versions.save_next_version(
                job_id=job.id, score=fixed_score, based_on_version=current_version.version
            )
            decision = accepted_decision(job=job, seen=current_version.version, fix=fix)
            ReviewDecisionRepository(session=session).save_decision(decision)
            session.commit()

    def save_accepted_decision_only(self, *, job: Job, fix: FixToAccept) -> None:
        """Save an accepted decision whose edits the current score no longer has a target for.

        No score version is saved for it: the test only needs a stored decision whose edits
        no longer fit, as if its target had disappeared when a page was read again.
        """
        with self.dependencies.session_factory() as session:
            current_version = ScoreVersionRepository(session=session).get_current_version(job.id)
            decision = accepted_decision(job=job, seen=current_version.version, fix=fix)
            ReviewDecisionRepository(session=session).save_decision(decision)
            session.commit()

    def reload_job(self, job: Job) -> Job:
        with self.dependencies.session_factory() as session:
            return JobRepository(session=session).get_job(job.id)

    def page(self, *, job: Job, page_number: int) -> JobPage:
        with self.dependencies.session_factory() as session:
            return PageRepository(session=session).list_pages(job.id)[page_number - 1]

    def current_score_version(self, job: Job) -> SavedScoreVersion:
        with self.dependencies.session_factory() as session:
            return ScoreVersionRepository(session=session).get_current_version(job.id)

    def decided_issue_ids(self, job: Job) -> list[str]:
        with self.dependencies.session_factory() as session:
            decisions = ReviewDecisionRepository(session=session).list_decisions(job.id)
        return [decision.issue_id for decision in decisions]


@pytest.fixture
def session_factory(app_settings: AppSettings) -> Iterator[sessionmaker[Session]]:
    engine = create_database_engine(app_settings.database_url)
    yield create_session_factory(engine)
    engine.dispose()


@pytest.fixture
def retry_settings(app_settings: AppSettings) -> AppSettings:
    # No waiting between attempts, so retried transient errors keep the tests fast.
    return app_settings.model_copy(update={"transcription_retry_base_delay_seconds": 0})


@pytest.fixture
def harness(
    retry_settings: AppSettings,
    session_factory: sessionmaker[Session],
    event_loop_runner: asyncio.Runner,
) -> RetryHarness:
    dependencies = WorkerDependencies(
        session_factory=session_factory,
        file_store=FileStore(data_directory=retry_settings.data_directory),
        settings=retry_settings,
        llm_client=ScriptedLlmClient(),
        event_loop_runner=event_loop_runner,
    )
    return RetryHarness(dependencies=dependencies)


def refusal() -> LlmRefusalError:
    return LlmRefusalError(message="refused", usage=SCRIPTED_USAGE)


def accepted_decision(*, job: Job, seen: ScoreVersion, fix: FixToAccept) -> RecordedDecision:
    return RecordedDecision(
        job_id=job.id,
        issue_id=IssueId(fix.issue_id),
        kind=DecisionKind.ACCEPT,
        seen_score_version=seen,
        produced_score_version=next_score_version(seen),
        accepted_edits=fix.edits,
    )


def measure_ids(saved_version: SavedScoreVersion) -> list[ElementId]:
    return [measure.element_id for measure in saved_version.score.parts[0].measures]


def test_a_read_retry_saves_the_next_version_with_every_page_and_returns_to_review(
    harness: RetryHarness,
) -> None:
    job = harness.job_in_review_with_a_failed_second_page()
    harness.queue_retry_of_the_failed_page(job)
    retry_client = ScriptedLlmClient()

    has_run_work = harness.worker(llm_client=retry_client).run_next_work()

    assert has_run_work
    saved_version = harness.current_score_version(job)
    assert saved_version.version == ScoreVersion(2)
    assert measure_ids(saved_version) == [FIRST_PAGE_MEASURE_ID, SECOND_PAGE_MEASURE_ID]
    assert harness.reload_job(job).state is JobState.READY_FOR_REVIEW
    assert harness.page(job=job, page_number=FAILED_PAGE_NUMBER).status is PageStatus.OK
    # Only the retried page was read with the AI; the other page came from its stored result.
    assert len(retry_client.requests) == 1


def test_the_retry_adds_its_tokens_to_the_job(harness: RetryHarness) -> None:
    job = harness.job_in_review_with_a_failed_second_page()
    tokens_before_retry = harness.reload_job(job).tokens_used
    harness.queue_retry_of_the_failed_page(job)

    harness.worker(llm_client=ScriptedLlmClient()).run_next_work()

    tokens_after_retry = harness.reload_job(job).tokens_used
    assert tokens_after_retry == tokens_before_retry + SCRIPTED_TOKENS_PER_CALL


def test_accepted_fixes_are_replayed_on_the_new_version(harness: RetryHarness) -> None:
    job = harness.job_in_review_with_a_failed_second_page()
    harness.accept_fix(job=job, fix=KEY_FIX_ON_PAGE_1)
    harness.queue_retry_of_the_failed_page(job)

    harness.worker(llm_client=ScriptedLlmClient()).run_next_work()

    saved_version = harness.current_score_version(job)
    assert saved_version.version == ScoreVersion(3)
    first_measure = saved_version.score.parts[0].measures[0]
    assert first_measure.printed_key_signature == KeySignature(fifths=2)
    assert harness.decided_issue_ids(job) == ["key:page1"]


def test_a_fix_that_no_longer_fits_is_dropped_with_its_decision(harness: RetryHarness) -> None:
    job = harness.job_in_review_with_a_failed_second_page()
    harness.save_accepted_decision_only(job=job, fix=FIX_OF_A_TIE_THAT_IS_GONE)
    harness.accept_fix(job=job, fix=KEY_FIX_ON_PAGE_1)
    harness.queue_retry_of_the_failed_page(job)

    harness.worker(llm_client=ScriptedLlmClient()).run_next_work()

    assert harness.decided_issue_ids(job) == ["key:page1"]
    first_measure = harness.current_score_version(job).score.parts[0].measures[0]
    assert first_measure.printed_key_signature == KeySignature(fifths=2)


def test_a_page_that_fails_again_keeps_the_score_and_shows_the_new_reason(
    harness: RetryHarness,
) -> None:
    job = harness.job_in_review_with_a_failed_second_page()
    harness.queue_retry_of_the_failed_page(job)
    unavailable = TransientLlmError(message="unavailable", usage=SCRIPTED_USAGE)

    harness.worker(llm_client=ScriptedLlmClient(then=unavailable)).run_next_work()

    retried_page = harness.page(job=job, page_number=FAILED_PAGE_NUMBER)
    assert retried_page.status is PageStatus.FAILED
    assert retried_page.failure_reason is PageFailureReason.PROVIDER_UNAVAILABLE
    assert harness.current_score_version(job).version == ScoreVersion(1)
    assert harness.reload_job(job).state is JobState.READY_FOR_REVIEW


def test_a_retry_after_the_sheet_budget_ran_out_still_reads_the_page(
    harness: RetryHarness, retry_settings: AppSettings
) -> None:
    job = harness.job_in_review_with_a_failed_second_page()
    harness.queue_retry_of_the_failed_page(job)
    spent_sheet_settings = retry_settings.model_copy(update={"sheet_token_limit": 1})

    harness.worker(llm_client=ScriptedLlmClient(), settings=spent_sheet_settings).run_next_work()

    assert harness.page(job=job, page_number=FAILED_PAGE_NUMBER).status is PageStatus.OK


def test_a_retry_stops_at_its_own_token_limit(
    harness: RetryHarness, retry_settings: AppSettings
) -> None:
    job = harness.job_in_review_with_a_failed_second_page()
    harness.queue_retry_of_the_failed_page(job)
    small_retry_settings = retry_settings.model_copy(
        update={
            "page_retry_token_limit": 1,
            "transcription_max_attempts": 3,
        }
    )
    unavailable = TransientLlmError(message="unavailable", usage=SCRIPTED_USAGE)
    retry_client = ScriptedLlmClient(then=unavailable)

    harness.worker(llm_client=retry_client, settings=small_retry_settings).run_next_work()

    retried_page = harness.page(job=job, page_number=FAILED_PAGE_NUMBER)
    assert retried_page.failure_reason is PageFailureReason.BUDGET_EXCEEDED
    assert len(retry_client.requests) == 1


def test_a_read_page_without_its_stored_result_fails_the_retry_without_any_call(
    harness: RetryHarness, retry_settings: AppSettings
) -> None:
    job = harness.job_in_review_with_a_failed_second_page()
    harness.queue_retry_of_the_failed_page(job)
    other_model_settings = retry_settings.model_copy(update={"transcription_model": "gpt-other"})
    retry_client = ScriptedLlmClient()

    harness.worker(llm_client=retry_client, settings=other_model_settings).run_next_work()

    retried_page = harness.page(job=job, page_number=FAILED_PAGE_NUMBER)
    assert retried_page.failure_reason is PageFailureReason.INTERNAL_ERROR
    assert retry_client.requests == []
    assert harness.reload_job(job).state is JobState.READY_FOR_REVIEW
    assert harness.current_score_version(job).version == ScoreVersion(1)


def test_an_unexpected_error_is_logged_by_type_only(
    harness: RetryHarness, retry_settings: AppSettings, caplog: pytest.LogCaptureFixture
) -> None:
    job = harness.job_in_review_with_a_failed_second_page()
    harness.queue_retry_of_the_failed_page(job)
    other_model_settings = retry_settings.model_copy(update={"transcription_model": "gpt-other"})

    harness.worker(llm_client=ScriptedLlmClient(), settings=other_model_settings).run_next_work()

    assert "retry failed with unexpected StoredTranscriptionMissingError" in caplog.text
    assert "no stored AI result" not in caplog.text


def test_a_crash_after_the_page_was_read_is_recovered_and_finished_for_free(
    harness: RetryHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = harness.job_in_review_with_a_failed_second_page()
    harness.queue_retry_of_the_failed_page(job)

    def crash_while_assembling(**_: object) -> None:
        raise SimulatedCrash

    with monkeypatch.context() as patch:
        patch.setattr(
            "app.services.reading.sheet_arrangement.assemble_score_from_voiced_pages",
            crash_while_assembling,
        )
        with pytest.raises(SimulatedCrash):
            harness.worker(llm_client=ScriptedLlmClient()).run_next_work()
    assert harness.page(job=job, page_number=FAILED_PAGE_NUMBER).status is PageStatus.READING
    assert harness.reload_job(job).state is JobState.RETRYING_PAGE
    restarted_client = ScriptedLlmClient()
    restarted_worker = harness.worker(llm_client=restarted_client)

    restarted_worker.recover_interrupted_jobs()
    restarted_worker.run_next_work()

    assert harness.page(job=job, page_number=FAILED_PAGE_NUMBER).status is PageStatus.OK
    assert harness.current_score_version(job).version == ScoreVersion(2)
    assert harness.reload_job(job).state is JobState.READY_FOR_REVIEW
    assert restarted_client.requests == []


def test_a_queued_retry_runs_before_an_uploaded_job(harness: RetryHarness) -> None:
    job = harness.job_in_review_with_a_failed_second_page()
    waiting_job = harness.upload_job()
    harness.queue_retry_of_the_failed_page(job)

    harness.worker(llm_client=ScriptedLlmClient()).run_next_work()

    assert harness.reload_job(job).state is JobState.READY_FOR_REVIEW
    assert harness.reload_job(waiting_job).state is JobState.UPLOADED


def test_without_a_queued_retry_the_next_work_is_the_uploaded_job(harness: RetryHarness) -> None:
    job = harness.upload_job()

    has_run_work = harness.worker(llm_client=ScriptedLlmClient()).run_next_work()

    assert has_run_work
    assert harness.reload_job(job).state is JobState.READY_FOR_REVIEW


def test_without_any_work_nothing_runs(harness: RetryHarness) -> None:
    assert not harness.worker(llm_client=ScriptedLlmClient()).run_next_work()


def test_a_bar_with_a_decided_duration_issue_is_taken_over_from_the_last_version(
    harness: RetryHarness,
) -> None:
    job = harness.job_in_review_with_a_failed_second_page()
    current_version = harness.current_score_version(job)
    part = current_version.score.parts[0]
    emptied_voice = replace(part.measures[0].voices[0], events=())
    decided_measure = replace(part.measures[0], voices=(emptied_voice,))
    decided_part = replace(part, measures=(decided_measure, *part.measures[1:]))
    decided_score = replace(current_version.score, parts=(decided_part,))
    issue_id = IssueId(f"measure_duration:{FIRST_PAGE_MEASURE_ID}:1")
    with harness.dependencies.session_factory() as session:
        ScoreVersionRepository(session=session).save_next_version(
            job_id=job.id, score=decided_score, based_on_version=current_version.version
        )
        keep = RecordedDecision(
            job_id=job.id,
            issue_id=issue_id,
            kind=DecisionKind.KEEP,
            seen_score_version=current_version.version,
            produced_score_version=None,
            accepted_edits=(),
        )
        ReviewDecisionRepository(session=session).save_decision(keep)
        session.commit()
    harness.queue_retry_of_the_failed_page(job)

    harness.worker(llm_client=ScriptedLlmClient()).run_next_work()

    retried_score = harness.current_score_version(job).score
    assert retried_score.parts[0].measures[0].voices == (emptied_voice,)
    assert harness.decided_issue_ids(job) == [issue_id]


def test_the_first_reading_and_a_retry_both_pre_correct(
    harness: RetryHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    corrected_scores: list[Score] = []

    def recording_pre_correction(score: Score) -> PreCorrection:
        corrected_scores.append(score)
        return pre_correct_bars(score)

    monkeypatch.setattr(
        "app.services.reading.sheet_arrangement.pre_correct_bars", recording_pre_correction
    )
    job = harness.job_in_review_with_a_failed_second_page()
    assert len(corrected_scores) == 1
    harness.queue_retry_of_the_failed_page(job)

    harness.worker(llm_client=ScriptedLlmClient()).run_next_work()

    assert len(corrected_scores) == 2


def lyrics_answer() -> LlmResponse:
    measure = {
        "system_number": 1,
        "staff_number": 1,
        "measure_number": 1,
        "voice_numbers": [1],
        "verse_number": 1,
        "syllables": [{"event_number": 1, "text": "Herr"}],
    }
    return LlmResponse(output_text=json.dumps({"measures": [measure]}), usage=SCRIPTED_USAGE)


def test_a_retry_keeps_the_words_read_in_the_language_of_the_sheet(
    harness: RetryHarness, retry_settings: AppSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def latin(_: SheetKnowledge) -> LyricsLanguage:
        return LyricsLanguage.LATIN

    monkeypatch.setattr(SheetKnowledge, "lyrics_language", latin)
    settings = retry_settings.model_copy(
        update={"transcription_read_lyrics": True, "transcription_parallel_pages": 1}
    )
    job = harness.upload_job()
    one_note_page = ScriptedLlmClient().then
    first_run_client = ScriptedLlmClient(outcomes=[one_note_page, lyrics_answer(), refusal()])
    harness.worker(llm_client=first_run_client, settings=settings).run_next_job()
    harness.queue_retry_of_the_failed_page(job)
    retry_client = ScriptedLlmClient(outcomes=[one_note_page, lyrics_answer()])

    harness.worker(llm_client=retry_client, settings=settings).run_next_work()

    saved_version = harness.current_score_version(job)
    sung_texts = [
        [lyric.text for note in notes_of_event(event) for lyric in note.lyrics]
        for measure in saved_version.score.parts[0].measures
        for event in measure.voices[0].events
    ]
    assert sung_texts == [["Herr"], ["Herr"]]
    assert "The words are in latin." in retry_client.requests[1].instructions

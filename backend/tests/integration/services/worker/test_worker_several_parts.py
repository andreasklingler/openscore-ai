"""The worker reads sheets with several staves per system into several parts, also on a retry."""

import asyncio
import json
from collections.abc import Iterator
from dataclasses import dataclass, replace

import pytest
from PIL import Image
from pydantic import JsonValue
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.job import (
    Job,
    JobState,
    PageStatus,
)
from app.domain.review.handling.apply_fix import (
    apply_score_edit,
)
from app.domain.review.model.decisions import (
    DecisionKind,
)
from app.domain.review.model.edits import (
    SetPrintedKeySignature,
)
from app.domain.review.model.issue_id import (
    IssueId,
)
from app.domain.review.model.issues import (
    IssueLevel,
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
from app.domain.score.basics.provenance import (
    ProvenanceOrigin,
)
from app.domain.score.basics.signatures import (
    KeySignature,
)
from app.domain.score.model.score import (
    Score,
)
from app.domain.sheet.layout import (
    PageLayout,
)
from app.imaging.pixels.page_analysis import (
    AnalyzedPage,
)
from app.llm.calls.client import (
    LlmResponse,
)
from app.llm.calls.errors import (
    LlmRefusalError,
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
    PageKey,
    PageRepository,
)
from app.storage.repositories.review_decision_repository import (
    ReviewDecisionRepository,
)
from app.storage.repositories.score_version_repository import (
    ScoreVersionRepository,
)
from tests.support.sample_pdfs import pdf_from_pages
from tests.support.scripted_llm_client import SCRIPTED_USAGE, ScriptedLlmClient
from tests.unit.imaging.synthetic_pages import (
    DrawnBarLine,
    DrawnStaff,
    blank_page,
    draw_bar_line,
    draw_staff,
)
from tests.unit.llm.transcription.sample_outputs import (
    sample_multi_staff_page_output,
    sample_note_output,
    sample_staff_output,
)
from tests.unit.llm.transcription.sample_voiced_outputs import sample_one_voice_measure_output

KEY_ISSUE_ID = IssueId("key:page1")
PRINT_D_MAJOR = SetPrintedKeySignature(
    element_id=ElementId("P1-pg1-m1"), key_signature=KeySignature(fifths=2)
)


def page_of_two_joined_staves(*, bar_line_x: int) -> Image.Image:
    """One system of two staves; another place of the bar line makes another image."""
    page = blank_page()
    upper_staff = DrawnStaff(top_line_y=100)
    lower_staff = DrawnStaff(top_line_y=300)
    draw_staff(page=page, staff=upper_staff)
    draw_staff(page=page, staff=lower_staff)
    draw_bar_line(
        page=page,
        bar_line=DrawnBarLine(x=bar_line_x, upper_staff=upper_staff, lower_staff=lower_staff),
    )
    return Image.fromarray(page)


def response_with_staves(*part_labels: str | None) -> LlmResponse:
    """One system with one staff of one note per label."""
    staves: list[JsonValue] = []
    for staff_number, part_label in enumerate(part_labels, start=1):
        measure = sample_one_voice_measure_output(events=[sample_note_output()])
        staff = sample_staff_output(system_number=1, staff_number=staff_number, measures=[measure])
        staff["part_label"] = part_label
        staves.append(staff)
    page_output = sample_multi_staff_page_output(staves=staves)
    return LlmResponse(output_text=json.dumps(page_output), usage=SCRIPTED_USAGE)


def refusal() -> LlmRefusalError:
    return LlmRefusalError(message="refused", usage=SCRIPTED_USAGE)


@dataclass(frozen=True, slots=True, kw_only=True)
class SeveralPartsHarness:
    """A worker on a fresh database, with helpers to run and retry a two-page duet."""

    dependencies: WorkerDependencies

    def run_next_work(self, *, llm_client: ScriptedLlmClient) -> None:
        JobWorker(dependencies=replace(self.dependencies, llm_client=llm_client)).run_next_work()

    def upload_duet(self) -> Job:
        pages = [page_of_two_joined_staves(bar_line_x=x) for x in (600, 800)]
        pdf_hash = self.dependencies.file_store.save_pdf(pdf_bytes=pdf_from_pages(pages=pages))
        new_job = NewJob(upload_file_name="duet.pdf", pdf_sha256=pdf_hash.sha256_hex)
        with self.dependencies.session_factory() as session:
            job = JobRepository(session=session).create_job(new_job)
            session.commit()
        return job

    def retry_page(self, *, page: PageKey, llm_client: ScriptedLlmClient) -> None:
        with self.dependencies.session_factory() as session:
            PageRepository(session=session).queue_page_retry(page)
            JobRepository(session=session).set_job_state(
                job_id=page.job_id, state=JobState.RETRYING_PAGE
            )
            session.commit()
        self.run_next_work(llm_client=llm_client)

    def accept_key_fix(self, job: Job) -> None:
        """Save an accepted fix on page 1 and the version it produced."""
        with self.dependencies.session_factory() as session:
            score_versions = ScoreVersionRepository(session=session)
            seen_version = score_versions.get_current_version(job.id)
            produced_version = score_versions.save_next_version(
                job_id=job.id,
                score=apply_score_edit(score=seen_version.score, edit=PRINT_D_MAJOR),
                based_on_version=seen_version.version,
            )
            decision = RecordedDecision(
                job_id=job.id,
                issue_id=KEY_ISSUE_ID,
                kind=DecisionKind.ACCEPT,
                seen_score_version=seen_version.version,
                produced_score_version=produced_version.version,
                accepted_edits=(PRINT_D_MAJOR,),
            )
            ReviewDecisionRepository(session=session).save_decision(decision)
            session.commit()

    def current_score(self, job: Job) -> Score:
        with self.dependencies.session_factory() as session:
            return ScoreVersionRepository(session=session).get_current_version(job.id).score

    def decided_issue_ids(self, job: Job) -> list[IssueId]:
        with self.dependencies.session_factory() as session:
            decisions = ReviewDecisionRepository(session=session).list_decisions(job.id)
        return [decision.issue_id for decision in decisions]

    def page_layout(self, page: PageKey) -> PageLayout | None:
        with self.dependencies.session_factory() as session:
            return PageRepository(session=session).get_page_layout(page)

    def page_status(self, page: PageKey) -> PageStatus:
        with self.dependencies.session_factory() as session:
            return PageRepository(session=session).get_page(page).status


@pytest.fixture
def session_factory(app_settings: AppSettings) -> Iterator[sessionmaker[Session]]:
    engine = create_database_engine(app_settings.database_url)
    yield create_session_factory(engine)
    engine.dispose()


@pytest.fixture
def harness(
    app_settings: AppSettings,
    session_factory: sessionmaker[Session],
    event_loop_runner: asyncio.Runner,
) -> SeveralPartsHarness:
    dependencies = WorkerDependencies(
        session_factory=session_factory,
        file_store=FileStore(data_directory=app_settings.data_directory),
        settings=app_settings,
        llm_client=ScriptedLlmClient(),
        event_loop_runner=event_loop_runner,
    )
    return SeveralPartsHarness(dependencies=dependencies)


def part_names(score: Score) -> list[str]:
    return [part.name for part in score.parts]


def fail_to_analyze(png_bytes: bytes) -> AnalyzedPage:
    del png_bytes
    message = "the analysis failed"
    raise AssertionError(message)


def test_a_sheet_with_two_staves_per_system_becomes_a_score_with_two_parts(
    harness: SeveralPartsHarness,
) -> None:
    job = harness.upload_duet()
    llm_client = ScriptedLlmClient(
        outcomes=[response_with_staves("Soprano", "Alto"), response_with_staves(None, None)]
    )

    harness.run_next_work(llm_client=llm_client)

    score = harness.current_score(job)
    assert part_names(score) == ["Soprano", "Alto"]
    assert [measure.element_id for measure in score.parts[1].measures] == ["P2-pg1-m1", "P2-pg2-m1"]


def test_the_layout_found_while_preparing_is_stored_and_sent_to_the_ai(
    harness: SeveralPartsHarness,
) -> None:
    job = harness.upload_duet()
    llm_client = ScriptedLlmClient(then=response_with_staves(None, None))

    harness.run_next_work(llm_client=llm_client)

    page_layout = harness.page_layout(PageKey(job_id=job.id, page_number=1))
    assert page_layout is not None
    assert page_layout.staff_counts == (2,)
    assert "- System 1: 2 staves" in llm_client.requests[0].instructions


def test_a_page_whose_layout_analysis_failed_is_read_without_a_hint(
    harness: SeveralPartsHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "app.services.reading.page_layout_finding.analyzed_page_from_png", fail_to_analyze
    )
    job = harness.upload_duet()
    llm_client = ScriptedLlmClient(then=response_with_staves(None, None))

    harness.run_next_work(llm_client=llm_client)

    assert "- System 1:" not in llm_client.requests[0].instructions
    assert harness.page_layout(PageKey(job_id=job.id, page_number=1)) is None
    assert part_names(harness.current_score(job)) == ["Part 1", "Part 2"]


def test_a_retry_sends_the_stored_layout_without_analyzing_the_page_again(
    harness: SeveralPartsHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = harness.upload_duet()
    second_page = PageKey(job_id=job.id, page_number=2)
    first_client = ScriptedLlmClient(outcomes=[response_with_staves(None, None), refusal()])
    harness.run_next_work(llm_client=first_client)
    # A page analyzed again would now have no layout, so its request would carry no hint.
    monkeypatch.setattr(
        "app.services.reading.page_layout_finding.analyzed_page_from_png", fail_to_analyze
    )
    retry_client = ScriptedLlmClient(then=response_with_staves(None, None))

    harness.retry_page(page=second_page, llm_client=retry_client)

    [retry_request] = retry_client.requests
    assert "- System 1: 2 staves" in retry_request.instructions
    assert harness.page_status(second_page) is PageStatus.OK


def test_parts_get_their_printed_names_when_the_first_page_is_read_on_a_retry(
    harness: SeveralPartsHarness,
) -> None:
    job = harness.upload_duet()
    first_client = ScriptedLlmClient(outcomes=[refusal(), response_with_staves(None, None)])
    harness.run_next_work(llm_client=first_client)
    assert part_names(harness.current_score(job)) == ["Part 1", "Part 2"]

    harness.retry_page(
        page=PageKey(job_id=job.id, page_number=1),
        llm_client=ScriptedLlmClient(then=response_with_staves("Soprano", "Alto")),
    )

    assert part_names(harness.current_score(job)) == ["Soprano", "Alto"]


def test_a_retried_page_with_one_more_staff_adds_a_part_and_keeps_accepted_fixes(
    harness: SeveralPartsHarness,
) -> None:
    job = harness.upload_duet()
    first_client = ScriptedLlmClient(outcomes=[response_with_staves(None, None), refusal()])
    harness.run_next_work(llm_client=first_client)
    harness.accept_key_fix(job)

    harness.retry_page(
        page=PageKey(job_id=job.id, page_number=2),
        llm_client=ScriptedLlmClient(then=response_with_staves(None, None, None)),
    )

    score = harness.current_score(job)
    assert part_names(score) == ["Part 1", "Part 2", "Part 3"]
    assert [measure.provenance.origin for measure in score.parts[2].measures] == [
        ProvenanceOrigin.IMPLIED_BY_LAYOUT,
        ProvenanceOrigin.READ,
    ]
    assert score.parts[0].measures[0].printed_key_signature == KeySignature(fifths=2)
    assert harness.decided_issue_ids(job) == [KEY_ISSUE_ID]


def test_the_worker_keeps_the_part_of_every_staff_with_the_job(
    harness: SeveralPartsHarness,
) -> None:
    job = harness.upload_duet()

    harness.run_next_work(llm_client=ScriptedLlmClient(then=response_with_staves(None, None)))

    with harness.dependencies.session_factory() as session:
        part_assignment = JobRepository(session=session).get_part_assignment(job.id)
    assert part_assignment is not None
    assert [part.element_id for part in part_assignment.parts] == ["P1", "P2"]
    assert len(part_assignment.staff_assignments) == 4


@pytest.mark.anyio
async def test_the_review_asks_to_check_parts_that_are_a_guess(
    harness: SeveralPartsHarness,
) -> None:
    job = harness.upload_duet()
    llm_client = ScriptedLlmClient(then=response_with_staves(None, None))
    await asyncio.to_thread(harness.run_next_work, llm_client=llm_client)
    with harness.dependencies.session_factory() as session:
        job_repository = JobRepository(session=session)
        part_assignment = job_repository.get_part_assignment(job.id)
        assert part_assignment is not None
        guessed = frozenset({part_assignment.staff_assignments[0].position})
        job_repository.save_part_assignment(
            job_id=job.id,
            part_assignment=replace(part_assignment, guessed_positions=guessed),
        )
        session.commit()
    review_service = ReviewService(
        session_factory=harness.dependencies.session_factory,
        file_store=harness.dependencies.file_store,
        check_settings=ReviewCheckSettings(rule_checks=RuleCheckSettings(), note_head_check=None),
    )

    review_state = await review_service.get_review_state(job.id)

    assert [
        (issue.level, issue.page_number)
        for issue in review_state.open_issues
        if issue.check_name == "guessed_part"
    ] == [(IssueLevel.SCORE, 1)]

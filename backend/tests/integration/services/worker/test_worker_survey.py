"""The worker's survey step: which page it looks at, what it stores and that it never blocks."""

import asyncio
import json
from collections.abc import Iterator
from dataclasses import replace

import pytest
from PIL import Image
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.job import (
    Job,
    JobState,
    PageStatus,
)
from app.domain.review.rule_checks.basics.settings import (
    RuleCheckSettings,
)
from app.domain.score.instruments.voice_type import (
    VoiceType,
)
from app.domain.sheet.layout import (
    PageLayout,
)
from app.domain.sheet.pages import (
    PageMetadata,
)
from app.domain.sheet.reading_choice import (
    PerformerChoice,
    ReadingChoice,
    ReadingStaffChoice,
)
from app.llm.calls.client import (
    LlmResponse,
    LlmTokenUsage,
)
from app.llm.calls.errors import (
    LlmRefusalError,
)
from app.services.reading.sheet_transcription import (
    SheetPage,
)
from app.services.review.review_service import (
    ReviewCheckSettings,
    ReviewService,
)
from app.services.survey.sheet_survey_step import (
    page_to_survey,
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
from app.storage.repositories.ai_usage_repository import (
    AiUsageRepository,
)
from app.storage.repositories.job_repository import (
    JobRepository,
    NewJob,
)
from app.storage.repositories.page_repository import (
    PageKey,
    PageRepository,
    page_key_of,
)
from app.storage.repositories.reading_choice_repository import (
    ReadingChoiceRepository,
)
from app.storage.repositories.score_version_repository import (
    ScoreVersionRepository,
)
from tests.support.sample_pdfs import (
    blank_page,
    page_with_ink_box,
    pdf_from_pages,
    pdf_with_ink_pages,
)
from tests.support.sample_surveys import survey_response
from tests.support.scripted_llm_client import (
    SCRIPTED_TOKENS_PER_CALL,
    SCRIPTED_USAGE,
    ScriptedLlmClient,
    one_note_page_response,
)
from tests.unit.imaging.synthetic_pages import PEN, STAFF_LEFT, DrawnStaff, draw_staff
from tests.unit.imaging.synthetic_pages import blank_page as drawn_page
from tests.unit.llm.survey.sample_outputs import (
    sample_survey_output,
    sample_survey_staff,
    sample_voice_performer,
)
from tests.unit.llm.transcription.sample_layouts import page_layout_with_staff_counts
from tests.unit.llm.transcription.sample_outputs import (
    sample_multi_staff_page_output,
    sample_note_output,
    sample_staff_output,
)
from tests.unit.llm.transcription.sample_voiced_outputs import sample_one_voice_measure_output


@pytest.fixture
def session_factory(app_settings: AppSettings) -> Iterator[sessionmaker[Session]]:
    engine = create_database_engine(app_settings.database_url)
    yield create_session_factory(engine)
    engine.dispose()


def upload_job(*, dependencies: WorkerDependencies, pdf_bytes: bytes | None = None) -> Job:
    pdf_hash = dependencies.file_store.save_pdf(
        pdf_bytes=pdf_bytes or pdf_with_ink_pages(page_count=1)
    )
    new_job = NewJob(upload_file_name="etude.pdf", pdf_sha256=pdf_hash.sha256_hex)
    with dependencies.session_factory() as session:
        job = JobRepository(session=session).create_job(new_job)
        session.commit()
    return job


@pytest.fixture
def worker_dependencies(
    app_settings: AppSettings,
    session_factory: sessionmaker[Session],
    event_loop_runner: asyncio.Runner,
) -> WorkerDependencies:
    return WorkerDependencies(
        session_factory=session_factory,
        file_store=FileStore(data_directory=app_settings.data_directory),
        settings=app_settings,
        llm_client=ScriptedLlmClient(),
        event_loop_runner=event_loop_runner,
    )


def run_job(*, dependencies: WorkerDependencies, llm_client: ScriptedLlmClient) -> Job:
    """Upload a one-page sheet, let the worker run it and return the job as it is then."""
    job = upload_job(dependencies=dependencies)
    JobWorker(dependencies=replace(dependencies, llm_client=llm_client)).run_next_job()
    with dependencies.session_factory() as session:
        return JobRepository(session=session).get_job(job.id)


def survey_key_of(*, session_factory: sessionmaker[Session], job: Job) -> str | None:
    with session_factory() as session:
        return JobRepository(session=session).get_survey_key(job.id)


def test_the_sheet_is_surveyed_before_it_is_read(
    worker_dependencies: WorkerDependencies,
) -> None:
    llm_client = ScriptedLlmClient(survey_outcome=survey_response())

    job = run_job(dependencies=worker_dependencies, llm_client=llm_client)

    assert job.state is JobState.READY_FOR_REVIEW
    assert len(llm_client.survey_requests) == 1
    assert survey_key_of(session_factory=worker_dependencies.session_factory, job=job) is not None
    # The survey's tokens count toward the job, on top of the one page reading.
    assert job.tokens_used == 2 * SCRIPTED_TOKENS_PER_CALL
    with worker_dependencies.session_factory() as session:
        usage = AiUsageRepository(session=session).list_usage(job.id)
    used_models = {model_usage.model for model_usage in usage}
    assert worker_dependencies.settings.survey_model in used_models


def test_a_failed_survey_does_not_stop_the_job(
    worker_dependencies: WorkerDependencies,
) -> None:
    refusal = LlmRefusalError(
        message="refused", usage=LlmTokenUsage(input_tokens=0, output_tokens=0)
    )
    llm_client = ScriptedLlmClient(survey_outcome=refusal)

    job = run_job(dependencies=worker_dependencies, llm_client=llm_client)

    assert job.state is JobState.READY_FOR_REVIEW
    assert survey_key_of(session_factory=worker_dependencies.session_factory, job=job) is None


def sheet_page(*, page_number: int, page_layout: PageLayout | None) -> SheetPage:
    return SheetPage(page_number=page_number, png_bytes=b"png", page_layout=page_layout)


def test_the_first_page_with_staves_is_surveyed() -> None:
    title_page = sheet_page(page_number=1, page_layout=PageLayout(systems=()))
    music_page = sheet_page(page_number=2, page_layout=page_layout_with_staff_counts(2))

    surveyed_page = page_to_survey(pages=[title_page, music_page])

    assert surveyed_page == music_page


def test_the_first_page_is_surveyed_when_no_page_has_staves() -> None:
    first_page = sheet_page(page_number=1, page_layout=None)
    second_page = sheet_page(page_number=2, page_layout=PageLayout(systems=()))

    surveyed_page = page_to_survey(pages=[first_page, second_page])

    assert surveyed_page == first_page


def test_a_job_interrupted_while_surveying_runs_again(
    worker_dependencies: WorkerDependencies,
) -> None:
    job = upload_job(dependencies=worker_dependencies)
    with worker_dependencies.session_factory() as session:
        JobRepository(session=session).set_job_state(job_id=job.id, state=JobState.SURVEYING)
        session.commit()

    JobWorker(dependencies=worker_dependencies).recover_interrupted_jobs()

    with worker_dependencies.session_factory() as session:
        recovered_job = JobRepository(session=session).get_job(job.id)
    assert recovered_job.state is JobState.UPLOADED
    assert recovered_job.recovery_count == 1


def test_the_survey_names_the_part_and_gives_the_title(
    worker_dependencies: WorkerDependencies,
) -> None:
    staff = sample_survey_staff(
        staff_number=1, performers=[sample_voice_performer(voice_type="tenor")]
    )
    survey_output = sample_survey_output(staves=[staff])
    survey_output["title"] = "Abendlied"
    answer = LlmResponse(output_text=json.dumps(survey_output), usage=SCRIPTED_USAGE)

    job = run_job(
        dependencies=worker_dependencies, llm_client=ScriptedLlmClient(survey_outcome=answer)
    )

    with worker_dependencies.session_factory() as session:
        score = ScoreVersionRepository(session=session).get_current_version(job.id).score
    assert score.title == "Abendlied"
    assert [part.name for part in score.parts] == ["Tenor"]
    assert score.parts[0].voice_type is VoiceType.TENOR


def open_issue_check_names(*, dependencies: WorkerDependencies, job: Job) -> list[str]:
    check_settings = ReviewCheckSettings(rule_checks=RuleCheckSettings(), note_head_check=None)
    service = ReviewService(
        session_factory=dependencies.session_factory,
        file_store=dependencies.file_store,
        check_settings=check_settings,
    )
    review_state = dependencies.event_loop_runner.run(service.get_review_state(job.id))
    return [issue.check_name for issue in review_state.open_issues]


def test_the_review_says_when_the_survey_failed(worker_dependencies: WorkerDependencies) -> None:
    refusal = LlmRefusalError(
        message="refused", usage=LlmTokenUsage(input_tokens=0, output_tokens=0)
    )

    job = run_job(
        dependencies=worker_dependencies, llm_client=ScriptedLlmClient(survey_outcome=refusal)
    )

    assert "survey_not_used" in open_issue_check_names(dependencies=worker_dependencies, job=job)


def test_a_surveyed_shared_staff_becomes_two_parts(
    worker_dependencies: WorkerDependencies,
) -> None:
    staff = sample_survey_staff(
        staff_number=1,
        performers=[
            sample_voice_performer(voice_type="soprano"),
            sample_voice_performer(voice_type="alto"),
        ],
    )
    answer = LlmResponse(
        output_text=json.dumps(sample_survey_output(staves=[staff])), usage=SCRIPTED_USAGE
    )

    job = run_job(
        dependencies=worker_dependencies, llm_client=ScriptedLlmClient(survey_outcome=answer)
    )

    with worker_dependencies.session_factory() as session:
        score = ScoreVersionRepository(session=session).get_current_version(job.id).score
    assert [part.name for part in score.parts] == ["Soprano", "Alto"]


def test_a_page_retry_keeps_the_surveyed_title(
    worker_dependencies: WorkerDependencies,
) -> None:
    survey_output = sample_survey_output(staves=[])
    survey_output["title"] = "Abendlied"
    answer = LlmResponse(output_text=json.dumps(survey_output), usage=SCRIPTED_USAGE)
    refusal = LlmRefusalError(message="refused", usage=SCRIPTED_USAGE)
    llm_client = ScriptedLlmClient(
        outcomes=[one_note_page_response(), refusal], survey_outcome=answer
    )
    # Two different pages: equal images would share one stored answer.
    two_pages_pdf = pdf_from_pages(pages=[page_with_ink_box(), blank_page()])
    job = upload_job(dependencies=worker_dependencies, pdf_bytes=two_pages_pdf)
    worker = JobWorker(dependencies=replace(worker_dependencies, llm_client=llm_client))
    worker.run_next_job()
    with worker_dependencies.session_factory() as session:
        pages = PageRepository(session=session).list_pages(job.id)
    (failed_page,) = [page for page in pages if page.status is PageStatus.FAILED]
    queue_retry_of_page(dependencies=worker_dependencies, page=page_key_of(failed_page))

    worker.run_next_page_retry()

    with worker_dependencies.session_factory() as session:
        saved_version = ScoreVersionRepository(session=session).get_current_version(job.id)
    assert saved_version.version == 2
    assert saved_version.score.title == "Abendlied"


def queue_retry_of_page(*, dependencies: WorkerDependencies, page: PageKey) -> None:
    with dependencies.session_factory() as session:
        PageRepository(session=session).queue_page_retry(page)
        JobRepository(session=session).set_job_state(
            job_id=page.job_id, state=JobState.RETRYING_PAGE
        )
        session.commit()


def upload_job_to_check_first(*, dependencies: WorkerDependencies) -> Job:
    pdf_hash = dependencies.file_store.save_pdf(pdf_bytes=pdf_with_ink_pages(page_count=1))
    new_job = NewJob(
        upload_file_name="etude.pdf", pdf_sha256=pdf_hash.sha256_hex, check_parts_first=True
    )
    with dependencies.session_factory() as session:
        job = JobRepository(session=session).create_job(new_job)
        session.commit()
    return job


def load_job(*, dependencies: WorkerDependencies, job: Job) -> Job:
    with dependencies.session_factory() as session:
        return JobRepository(session=session).get_job(job.id)


def test_a_job_to_check_first_waits_and_reads_once_confirmed(
    worker_dependencies: WorkerDependencies,
) -> None:
    llm_client = ScriptedLlmClient(survey_outcome=survey_response())
    worker = JobWorker(dependencies=replace(worker_dependencies, llm_client=llm_client))
    job = upload_job_to_check_first(dependencies=worker_dependencies)

    worker.run_next_work()
    waiting_job = load_job(dependencies=worker_dependencies, job=job)
    has_run_while_unconfirmed = worker.run_next_work()
    choice = ReadingChoice(
        staves=(
            ReadingStaffChoice(staff_number=1, performers=(PerformerChoice(name="Vorsänger"),)),
        ),
        metadata=PageMetadata(title="Confirmed title"),
    )
    with worker_dependencies.session_factory() as session:
        ReadingChoiceRepository(session=session).save_choice(job_id=job.id, choice=choice)
        session.commit()
    worker.run_next_work()

    assert waiting_job.state is JobState.AWAITING_CHOICE
    assert not has_run_while_unconfirmed
    assert load_job(dependencies=worker_dependencies, job=job).state is JobState.READY_FOR_REVIEW
    with worker_dependencies.session_factory() as session:
        score = ScoreVersionRepository(session=session).get_current_version(job.id).score
    assert score.title == "Confirmed title"
    assert [part.name for part in score.parts] == ["Vorsänger"]


def test_a_failed_survey_does_not_make_a_job_wait(
    worker_dependencies: WorkerDependencies,
) -> None:
    refusal = LlmRefusalError(message="refused", usage=SCRIPTED_USAGE)
    llm_client = ScriptedLlmClient(survey_outcome=refusal)
    job = upload_job_to_check_first(dependencies=worker_dependencies)

    JobWorker(dependencies=replace(worker_dependencies, llm_client=llm_client)).run_next_job()

    assert load_job(dependencies=worker_dependencies, job=job).state is JobState.READY_FOR_REVIEW


def test_a_recovered_job_with_a_confirmed_choice_does_not_wait_again(
    worker_dependencies: WorkerDependencies,
) -> None:
    llm_client = ScriptedLlmClient(survey_outcome=survey_response())
    job = upload_job_to_check_first(dependencies=worker_dependencies)
    choice = ReadingChoice(
        staves=(
            ReadingStaffChoice(staff_number=1, performers=(PerformerChoice(name="Vorsänger"),)),
        ),
        metadata=PageMetadata(),
    )
    with worker_dependencies.session_factory() as session:
        ReadingChoiceRepository(session=session).save_choice(job_id=job.id, choice=choice)
        session.commit()

    JobWorker(dependencies=replace(worker_dependencies, llm_client=llm_client)).run_next_work()

    assert load_job(dependencies=worker_dependencies, job=job).state is JobState.READY_FOR_REVIEW


def page_with_two_joined_staves(*, mark_x: int) -> Image.Image:
    """A page on which image analysis finds one system of two staves.

    The mark makes pages differ, so they do not share one stored answer.
    """
    page = drawn_page(width=1200, height=600)
    for top_line_y in (100, 260):
        draw_staff(page=page, staff=DrawnStaff(top_line_y=top_line_y))
    # The opening line joins the two staves into one system.
    page[100:342, STAFF_LEFT : STAFF_LEFT + 3] = PEN
    page[500:520, mark_x : mark_x + 20] = PEN
    return Image.fromarray(page)


def two_staff_page_response() -> LlmResponse:
    """A valid answer: one system of two staves with one note each."""
    measure = sample_one_voice_measure_output(events=[sample_note_output()])
    staves = [
        sample_staff_output(system_number=1, staff_number=number, measures=[measure])
        for number in (1, 2)
    ]
    page_output = sample_multi_staff_page_output(staves=staves)
    return LlmResponse(output_text=json.dumps(page_output), usage=SCRIPTED_USAGE)


def test_a_page_retry_of_a_job_with_a_skipped_staff_sends_the_choice_again(
    worker_dependencies: WorkerDependencies,
) -> None:
    refusal = LlmRefusalError(message="refused", usage=SCRIPTED_USAGE)
    llm_client = ScriptedLlmClient(
        outcomes=[two_staff_page_response(), refusal],
        then=two_staff_page_response(),
        survey_outcome=survey_response(),
    )
    worker = JobWorker(dependencies=replace(worker_dependencies, llm_client=llm_client))
    two_pages_pdf = pdf_from_pages(
        pages=[page_with_two_joined_staves(mark_x=300), page_with_two_joined_staves(mark_x=600)]
    )
    job = upload_job(dependencies=worker_dependencies, pdf_bytes=two_pages_pdf)
    choice = ReadingChoice(
        staves=(
            ReadingStaffChoice(staff_number=1, performers=(PerformerChoice(name="Vorsänger"),)),
            ReadingStaffChoice(
                staff_number=2, performers=(PerformerChoice(name="Orgel"),), is_skipped=True
            ),
        ),
        metadata=PageMetadata(),
    )
    with worker_dependencies.session_factory() as session:
        ReadingChoiceRepository(session=session).save_choice(job_id=job.id, choice=choice)
        session.commit()
    worker.run_next_job()
    with worker_dependencies.session_factory() as session:
        pages = PageRepository(session=session).list_pages(job.id)
    (failed_page,) = [page for page in pages if page.status is PageStatus.FAILED]
    queue_retry_of_page(dependencies=worker_dependencies, page=page_key_of(failed_page))

    worker.run_next_page_retry()

    assert len(llm_client.requests) == 3
    assert all('"Vorsänger"' in request.instructions for request in llm_client.requests)
    with worker_dependencies.session_factory() as session:
        saved_version = ScoreVersionRepository(session=session).get_current_version(job.id)
    assert saved_version.version == 2

"""The confirm step routes: the survey a job shows and the choice it takes."""

import json
from dataclasses import replace
from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient
from pydantic import JsonValue

from app.api.jobs import (
    JobListResponse,
    JobResponse,
)
from app.api.reading_choice import (
    SurveyResponse,
)
from app.core.config import (
    AppSettings,
)
from app.domain.jobs.job import (
    JobId,
    JobState,
)
from app.domain.score.instruments.instrument_transposition import (
    InstrumentKey,
)
from app.domain.score.instruments.voice_type import (
    VoiceType,
)
from app.domain.shared.errors import (
    ErrorCode,
)
from app.domain.sheet.layout import (
    PageLayout,
)
from app.main import (
    create_app,
)
from app.storage.repositories.job_repository import (
    JobRepository,
)
from app.storage.repositories.page_repository import (
    PageKey,
    PageRepository,
)
from app.storage.repositories.reading_choice_repository import (
    ReadingChoiceRepository,
)
from app.storage.repositories.stored_survey_repository import (
    StoredSurveyRepository,
    survey_key_text,
)
from tests.integration.api.stored_jobs import StoredJobs, read_error_code
from tests.support.sample_pdfs import pdf_with_ink_pages
from tests.support.sample_surveys import sample_survey_record
from tests.unit.llm.survey.sample_outputs import (
    sample_instrument_performer,
    sample_survey_output,
    sample_survey_staff,
    sample_voice_performer,
)
from tests.unit.llm.transcription.sample_layouts import page_layout_with_staff_counts

JOBS_URL = "/api/v1/jobs"

STAFF_CHOICE: dict[str, JsonValue] = {
    "staff_number": 1,
    "performers": [{"name": " Sopran ", "voice_type": "soprano"}],
}


@pytest.fixture
def client(app_settings: AppSettings) -> TestClient:
    return TestClient(create_app(settings=app_settings))


def waiting_job_id(stored_jobs: StoredJobs) -> str:
    job = stored_jobs.create_job_with_pages(state=JobState.AWAITING_CHOICE)
    return str(job.id)


def test_the_choice_of_a_waiting_job_is_stored(client: TestClient, stored_jobs: StoredJobs) -> None:
    job = stored_jobs.create_job_with_pages(state=JobState.AWAITING_CHOICE)
    body = {"staves": [STAFF_CHOICE], "title": "Abendlied", "composer": "  "}
    unconfirmed = JobResponse.model_validate_json(client.get(f"{JOBS_URL}/{job.id}").content)
    assert not unconfirmed.has_reading_choice

    response = client.post(f"{JOBS_URL}/{job.id}/reading-choice", json=body)

    assert response.status_code == HTTPStatus.OK
    confirmed_job = JobResponse.model_validate_json(response.content)
    assert confirmed_job.state is JobState.AWAITING_CHOICE
    assert confirmed_job.has_reading_choice
    listed = JobListResponse.model_validate_json(client.get(JOBS_URL).content)
    assert [listed_job.has_reading_choice for listed_job in listed.jobs] == [True]
    with stored_jobs.session_factory() as session:
        choice = ReadingChoiceRepository(session=session).find_choice(job.id)
    assert choice is not None
    assert choice.metadata.title == "Abendlied"
    assert choice.metadata.composer is None
    assert choice.staves[0].performers[0].name == "Sopran"
    assert choice.staves[0].performers[0].voice_type is VoiceType.SOPRANO


def test_a_job_that_is_not_waiting_takes_no_choice(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_with_pages(state=JobState.REVIEWED)

    response = client.post(f"{JOBS_URL}/{job.id}/reading-choice", json={"staves": [STAFF_CHOICE]})

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.JOB_STATE_CONFLICT


@pytest.mark.parametrize(
    "staff",
    [
        {**STAFF_CHOICE, "staff_number": 2},
        {**STAFF_CHOICE, "is_skipped": True},
        {**STAFF_CHOICE, "performers": []},
        {**STAFF_CHOICE, "performers": [{"name": "  "}]},
        {**STAFF_CHOICE, "performers": [{"name": "Sop\u000bran"}]},
        {**STAFF_CHOICE, "performers": [{"name": "Alt\uffff"}]},
        {
            **STAFF_CHOICE,
            "performers": [{"name": "x", "voice_type": "alto", "instrument": "piano"}],
        },
        {**STAFF_CHOICE, "performers": [{"name": "x", "instrument_key": "f"}]},
    ],
)
def test_answers_that_do_not_fit_together_are_refused(
    client: TestClient, stored_jobs: StoredJobs, staff: dict[str, JsonValue]
) -> None:
    job_id = waiting_job_id(stored_jobs)

    response = client.post(f"{JOBS_URL}/{job_id}/reading-choice", json={"staves": [staff]})

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert read_error_code(response.content) is ErrorCode.INVALID_REQUEST


def test_a_job_without_a_survey_has_none_to_show(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job_id = waiting_job_id(stored_jobs)

    response = client.get(f"{JOBS_URL}/{job_id}/survey")

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_the_upload_can_ask_to_check_the_parts_first(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    uploaded_file = ("etude.pdf", pdf_with_ink_pages(page_count=1), "application/pdf")

    response = client.post(
        JOBS_URL, files={"file": uploaded_file}, data={"check_parts_first": "true"}
    )

    job = JobResponse.model_validate_json(response.content)
    with stored_jobs.session_factory() as session:
        assert JobRepository(session=session).get_check_parts_first(JobId(job.id))


def test_a_job_shows_what_its_survey_found(client: TestClient, stored_jobs: StoredJobs) -> None:
    job = stored_jobs.create_job_with_pages(state=JobState.AWAITING_CHOICE)
    record = sample_survey_record()
    with stored_jobs.session_factory() as session:
        StoredSurveyRepository(session=session).save_survey(record)
        JobRepository(session=session).save_survey_key(
            job_id=job.id, survey_key=survey_key_text(record.cache_key)
        )
        session.commit()

    response = client.get(f"{JOBS_URL}/{job.id}/survey")

    survey = SurveyResponse.model_validate_json(response.content)
    assert survey.page_number == 1
    assert [staff.staff_number for staff in survey.staves] == [1]
    assert survey.staves[0].performers[0].voice_type is VoiceType.SOPRANO


def test_the_survey_names_the_first_page_that_has_staves(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_with_pages(state=JobState.AWAITING_CHOICE)
    record = sample_survey_record()
    with stored_jobs.session_factory() as session:
        page_repository = PageRepository(session=session)
        page_repository.save_page_layout(
            page=PageKey(job_id=job.id, page_number=1), page_layout=PageLayout(systems=())
        )
        page_repository.save_page_layout(
            page=PageKey(job_id=job.id, page_number=2),
            page_layout=page_layout_with_staff_counts(2),
        )
        StoredSurveyRepository(session=session).save_survey(record)
        JobRepository(session=session).save_survey_key(
            job_id=job.id, survey_key=survey_key_text(record.cache_key)
        )
        session.commit()

    response = client.get(f"{JOBS_URL}/{job.id}/survey")

    assert SurveyResponse.model_validate_json(response.content).page_number == 2


def test_the_key_of_a_transposing_instrument_is_stored(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_with_pages(state=JobState.AWAITING_CHOICE)
    horn = {"name": "Horn", "instrument": "horn", "instrument_key": "e_flat"}
    staff = {"staff_number": 1, "performers": [horn]}

    response = client.post(f"{JOBS_URL}/{job.id}/reading-choice", json={"staves": [staff]})

    assert response.status_code == HTTPStatus.OK
    with stored_jobs.session_factory() as session:
        choice = ReadingChoiceRepository(session=session).find_choice(job.id)
    assert choice is not None
    assert choice.staves[0].performers[0].instrument_key is InstrumentKey.E_FLAT


def test_the_survey_names_the_key_printed_at_a_staff(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_with_pages(state=JobState.AWAITING_CHOICE)
    performers = [
        sample_instrument_performer(instrument="horn"),
        sample_voice_performer(voice_type="alto"),
    ]
    staff = sample_survey_staff(staff_number=1, performers=performers)
    staff["printed_label"] = "Horn in F"
    record = replace(
        sample_survey_record(), output_json=json.dumps(sample_survey_output(staves=[staff]))
    )
    with stored_jobs.session_factory() as session:
        StoredSurveyRepository(session=session).save_survey(record)
        JobRepository(session=session).save_survey_key(
            job_id=job.id, survey_key=survey_key_text(record.cache_key)
        )
        session.commit()

    response = client.get(f"{JOBS_URL}/{job.id}/survey")

    survey = SurveyResponse.model_validate_json(response.content)
    horn, alto = survey.staves[0].performers
    assert horn.instrument_key is InstrumentKey.F
    assert alto.instrument_key is None

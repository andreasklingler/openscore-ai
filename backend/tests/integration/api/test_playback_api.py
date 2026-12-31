"""The playback route: what a read job sounds like."""

from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

from app.core.config import AppSettings
from app.domain.jobs.job import JobState
from app.domain.shared.errors import ErrorCode
from app.main import create_app
from tests.integration.api.stored_jobs import StoredJobs, read_error_code
from tests.support.sample_scores import score_with_a_tie_into_a_rest

JOBS_URL = "/api/v1/jobs"


@pytest.fixture
def client(app_settings: AppSettings) -> TestClient:
    return TestClient(create_app(settings=app_settings))


def test_a_read_job_plays_at_the_configured_tempo(
    client: TestClient, stored_jobs: StoredJobs, app_settings: AppSettings
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())

    response = client.get(f"{JOBS_URL}/{job.id}/playback")

    assert response.status_code == HTTPStatus.OK
    playback = response.json()
    assert playback["quarter_notes_per_minute"] == app_settings.midi_tempo
    assert playback["measures"][0] == {"measure_index": 0, "start": 0.0, "length": 2.0}
    assert playback["lines"][0]["notes"][0]["element_ids"]


def test_a_transposed_piece_sounds_higher(client: TestClient, stored_jobs: StoredJobs) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    url = f"{JOBS_URL}/{job.id}/playback"

    stored_note = client.get(url).json()["lines"][0]["notes"][0]
    moved_note = client.get(url, params={"semitones": 2}).json()["lines"][0]["notes"][0]

    assert moved_note["midi_pitch"] == stored_note["midi_pitch"] + 2


def test_a_job_that_is_still_being_read_cannot_be_played(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_with_pages(state=JobState.TRANSCRIBING)

    response = client.get(f"{JOBS_URL}/{job.id}/playback")

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) == ErrorCode.JOB_STATE_CONFLICT

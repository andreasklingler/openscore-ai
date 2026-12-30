from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

from app.api.uploads.library import LibraryResponse, PieceResponse
from app.core.config import AppSettings
from app.domain.jobs.job import Job
from app.main import create_app
from tests.integration.api.stored_jobs import StoredJobs
from tests.support.sample_scores import smallest_score

LIBRARY_URL = "/api/v1/library"


@pytest.fixture
def client(app_settings: AppSettings) -> TestClient:
    return TestClient(create_app(settings=app_settings))


def save_labels(*, client: TestClient, job: Job, body: dict[str, object]) -> PieceResponse:
    response = client.put(f"/api/v1/jobs/{job.id}/piece-labels", json=body)
    assert response.status_code == HTTPStatus.OK
    return PieceResponse.model_validate_json(response.content)


def labels_body(*, title: str, tags: list[str]) -> dict[str, object]:
    return {"title": title, "composer": "", "first_words": "", "tags": tags}


def listed_piece(client: TestClient) -> PieceResponse:
    library = LibraryResponse.model_validate_json(client.get(LIBRARY_URL).content)
    [piece] = library.pieces
    return piece


def test_the_users_title_and_tags_are_listed_and_can_be_taken_back(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    title_on_sheet = listed_piece(client).title

    save_labels(client=client, job=job, body=labels_body(title="Evening song", tags=["Advent"] * 2))
    renamed = listed_piece(client)
    save_labels(client=client, job=job, body=labels_body(title="", tags=[]))
    reset = listed_piece(client)

    assert (renamed.title, renamed.tags) == ("Evening song", ["Advent"])
    assert (reset.title, reset.tags) == (title_on_sheet, [])


def test_deleting_a_tagged_piece_works(client: TestClient, stored_jobs: StoredJobs) -> None:
    job = stored_jobs.create_job()
    save_labels(client=client, job=job, body=labels_body(title="Motet", tags=["Lent"]))

    response = client.delete(f"/api/v1/jobs/{job.id}")

    assert response.status_code == HTTPStatus.NO_CONTENT

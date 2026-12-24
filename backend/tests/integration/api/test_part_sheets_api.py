import asyncio
from collections.abc import Iterator
from dataclasses import replace
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app.api.review import (
    ReviewStateResponse,
)
from app.core.config import (
    AppSettings,
)
from app.domain.jobs.job import (
    JobId,
    JobState,
)
from app.domain.part_sheets.review_layer import (
    NOTE_CHECK_NAME,
)
from app.domain.score.basics.pitch import (
    Step,
)
from app.domain.score.model.events import (
    Note,
)
from app.main import (
    create_app,
)
from app.services.part_sheets import (
    part_sheet_service,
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
)
from app.storage.repositories.score_version_repository import (
    ScoreVersionRepository,
)
from tests.support.sample_pdfs import pdf_with_ink_pages
from tests.support.scripted_llm_client import ScriptedLlmClient


@pytest.fixture
def client(app_settings: AppSettings) -> Iterator[TestClient]:
    with TestClient(create_app(settings=app_settings)) as test_client:
        yield test_client


def upload_job(client: TestClient) -> str:
    files = {"file": ("choir.pdf", pdf_with_ink_pages(page_count=1), "application/pdf")}
    return client.post("/api/v1/jobs", files=files).json()["id"]


def upload_part_sheet(*, client: TestClient, job_id: str, content: bytes) -> Response:
    files = {"file": ("soprano.pdf", content, "application/pdf")}
    return client.post(f"/api/v1/jobs/{job_id}/part-sheets", files=files)


def test_an_uploaded_part_sheet_is_listed_and_waits_to_be_read(client: TestClient) -> None:
    job_id = upload_job(client)

    upload_part_sheet(client=client, job_id=job_id, content=pdf_with_ink_pages(page_count=2))

    listed = client.get(f"/api/v1/jobs/{job_id}/part-sheets").json()["part_sheets"]
    assert [(sheet["source_number"], sheet["state"]) for sheet in listed] == [(2, "uploaded")]


def test_a_file_that_is_no_pdf_is_refused(client: TestClient) -> None:
    job_id = upload_job(client)

    response = upload_part_sheet(client=client, job_id=job_id, content=b"not a pdf")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_upload"


def test_a_part_sheet_of_an_unknown_job_is_not_found(client: TestClient) -> None:
    unknown_job = "00000000-0000-4000-8000-000000000009"

    response = client.get(f"/api/v1/jobs/{unknown_job}/part-sheets")

    assert response.status_code == 404


def test_removing_a_part_sheet_removes_its_file(
    client: TestClient, app_settings: AppSettings
) -> None:
    job_id = upload_job(client)
    upload_part_sheet(client=client, job_id=job_id, content=pdf_with_ink_pages(page_count=2))
    stored_files = app_settings.data_directory.rglob("*.pdf")
    file_count_with_sheet = len(list(stored_files))

    response = client.delete(f"/api/v1/jobs/{job_id}/part-sheets/2")

    assert response.status_code == 204
    assert len(list(app_settings.data_directory.rglob("*.pdf"))) == file_count_with_sheet - 1
    assert client.get(f"/api/v1/jobs/{job_id}/part-sheets").json()["part_sheets"] == []


def set_job_state(*, app_settings: AppSettings, job_id: str, state: JobState) -> None:
    with create_session_factory(create_database_engine(app_settings.database_url))() as session:
        JobRepository(session=session).set_job_state(job_id=JobId(UUID(job_id)), state=state)
        session.commit()


def test_a_finished_job_takes_no_part_sheets(client: TestClient, app_settings: AppSettings) -> None:
    job_id = upload_job(client)
    set_job_state(app_settings=app_settings, job_id=job_id, state=JobState.REVIEWED)

    response = upload_part_sheet(
        client=client, job_id=job_id, content=pdf_with_ink_pages(page_count=2)
    )

    assert response.status_code == 409


def test_a_job_takes_only_so_many_part_sheets(
    client: TestClient, app_settings: AppSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(part_sheet_service, "MAXIMUM_PART_SHEETS_PER_JOB", 1)
    job_id = upload_job(client)
    upload_part_sheet(client=client, job_id=job_id, content=pdf_with_ink_pages(page_count=2))
    file_count = len(list(app_settings.data_directory.rglob("*.pdf")))

    response = upload_part_sheet(
        client=client, job_id=job_id, content=pdf_with_ink_pages(page_count=3)
    )

    assert response.status_code == 422
    assert len(client.get(f"/api/v1/jobs/{job_id}/part-sheets").json()["part_sheets"]) == 1
    assert len(list(app_settings.data_directory.rglob("*.pdf"))) == file_count


def run_worker_once(app_settings: AppSettings) -> None:
    session_factory = create_session_factory(create_database_engine(app_settings.database_url))
    with asyncio.Runner() as event_loop_runner:
        dependencies = WorkerDependencies(
            session_factory=session_factory,
            file_store=FileStore(data_directory=app_settings.data_directory),
            settings=app_settings,
            llm_client=ScriptedLlmClient(),
            event_loop_runner=event_loop_runner,
        )
        JobWorker(dependencies=dependencies).run_next_work()


def job_with_a_read_part_sheet(*, client: TestClient, app_settings: AppSettings) -> str:
    job_id = upload_job(client)
    run_worker_once(app_settings)
    upload_part_sheet(client=client, job_id=job_id, content=pdf_with_ink_pages(page_count=2))
    run_worker_once(app_settings)
    return job_id


def choose_part(*, client: TestClient, job_id: str, part_id: str | None) -> Response:
    return client.put(f"/api/v1/jobs/{job_id}/part-sheets/2/part", json={"part_id": part_id})


def test_a_read_sheet_comes_with_a_suggestion_until_the_user_confirms(
    client: TestClient, app_settings: AppSettings
) -> None:
    job_id = job_with_a_read_part_sheet(client=client, app_settings=app_settings)

    listed = client.get(f"/api/v1/jobs/{job_id}/part-sheets").json()
    response = choose_part(client=client, job_id=job_id, part_id="P1")

    assert [part["part_id"] for part in listed["score_parts"]] == ["P1"]
    assert listed["part_sheets"][0]["suggested_part_id"] == "P1"
    assert listed["part_sheets"][0]["matched_part_id"] is None
    assert response.json()["matched_part_id"] == "P1"


def test_a_part_the_score_does_not_have_is_refused(
    client: TestClient, app_settings: AppSettings
) -> None:
    job_id = job_with_a_read_part_sheet(client=client, app_settings=app_settings)

    response = choose_part(client=client, job_id=job_id, part_id="P9")

    assert response.status_code == 422


def test_an_unread_sheet_cannot_be_matched(client: TestClient, app_settings: AppSettings) -> None:
    job_id = upload_job(client)
    run_worker_once(app_settings)
    upload_part_sheet(client=client, job_id=job_id, content=pdf_with_ink_pages(page_count=2))

    response = choose_part(client=client, job_id=job_id, part_id="P1")

    assert response.status_code == 409


def test_a_confirmed_part_can_be_taken_back(client: TestClient, app_settings: AppSettings) -> None:
    job_id = job_with_a_read_part_sheet(client=client, app_settings=app_settings)
    choose_part(client=client, job_id=job_id, part_id="P1")

    response = choose_part(client=client, job_id=job_id, part_id=None)

    listed = client.get(f"/api/v1/jobs/{job_id}/part-sheets").json()["part_sheets"]
    assert response.json()["matched_part_id"] is None
    assert listed[0]["suggested_part_id"] == "P1"


def test_no_part_is_chosen_once_the_review_is_finished(
    client: TestClient, app_settings: AppSettings
) -> None:
    job_id = job_with_a_read_part_sheet(client=client, app_settings=app_settings)
    set_job_state(app_settings=app_settings, job_id=job_id, state=JobState.REVIEWED)

    response = choose_part(client=client, job_id=job_id, part_id="P1")

    assert response.status_code == 409


def misread_the_first_note(*, app_settings: AppSettings, job_id: str) -> None:
    """Save a score version whose first note is a step higher than the sheet's."""
    with create_session_factory(create_database_engine(app_settings.database_url))() as session:
        repository = ScoreVersionRepository(session=session)
        current = repository.get_current_version(JobId(UUID(job_id)))
        score = current.score
        part = score.parts[0]
        measure = part.measures[0]
        voice = measure.voices[0]
        first = voice.events[0]
        assert isinstance(first, Note)
        misread = replace(first, pitch=replace(first.pitch, step=Step.B))
        voice = replace(voice, events=(misread, *voice.events[1:]))
        measure = replace(measure, voices=(voice, *measure.voices[1:]))
        part = replace(part, measures=(measure, *part.measures[1:]))
        repository.save_next_version(
            job_id=JobId(UUID(job_id)),
            score=replace(score, parts=(part, *score.parts[1:])),
            based_on_version=current.version,
        )
        session.commit()


def part_sheet_issues(client: TestClient, job_id: str) -> list[dict[str, object]]:
    state = ReviewStateResponse.model_validate(client.get(f"/api/v1/jobs/{job_id}/review").json())
    return [
        issue.model_dump(mode="json")
        for issue in state.open_issues
        if issue.check_name == NOTE_CHECK_NAME
    ]


def test_a_confirmed_sheet_that_differs_raises_an_issue_that_can_be_accepted(
    client: TestClient, app_settings: AppSettings
) -> None:
    job_id = job_with_a_read_part_sheet(client=client, app_settings=app_settings)
    misread_the_first_note(app_settings=app_settings, job_id=job_id)
    before_confirming = part_sheet_issues(client, job_id)
    choose_part(client=client, job_id=job_id, part_id="P1")

    (issue,) = part_sheet_issues(client, job_id)
    review = client.get(f"/api/v1/jobs/{job_id}/review").json()
    accepted = client.post(
        f"/api/v1/jobs/{job_id}/decisions",
        json={
            "issue_id": issue["issue_id"],
            "kind": "accept",
            "score_version": review["score_version"],
        },
    )

    assert before_confirming == []
    assert accepted.status_code == 200
    assert part_sheet_issues(client, job_id) == []


def test_a_sheet_page_image_is_served_and_the_issue_points_at_it(
    client: TestClient, app_settings: AppSettings
) -> None:
    job_id = job_with_a_read_part_sheet(client=client, app_settings=app_settings)
    misread_the_first_note(app_settings=app_settings, job_id=job_id)
    choose_part(client=client, job_id=job_id, part_id="P1")

    state = ReviewStateResponse.model_validate(client.get(f"/api/v1/jobs/{job_id}/review").json())
    (place,) = [
        issue.part_sheet_place
        for issue in state.open_issues
        if issue.check_name == NOTE_CHECK_NAME and issue.part_sheet_place is not None
    ]
    image = client.get(
        f"/api/v1/jobs/{job_id}/part-sheets/{place.source_number}/pages/{place.page_number}/image"
    )
    missing = client.get(f"/api/v1/jobs/{job_id}/part-sheets/2/pages/9/image")

    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"
    assert missing.status_code == 404

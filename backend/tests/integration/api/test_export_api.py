"""The export route: a reviewed job as a MusicXML, MIDI or PDF download."""

from dataclasses import replace
from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.job import (
    Job,
    JobState,
)
from app.domain.jobs.part_sheet import (
    PartSheetKey,
)
from app.domain.review.corrections.pre_correction import (
    pre_correct_bars,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.marks.lyrics import (
    Lyric,
    Syllabic,
)
from app.domain.score.model.events import (
    notes_of_event,
)
from app.domain.score.model.score import (
    Score,
)
from app.domain.score.model.source_scores import (
    score_as_source,
)
from app.domain.shared.errors import (
    ErrorCode,
)
from app.main import (
    create_app,
)
from app.services.export import (
    export_service,
)
from app.storage.repositories.part_sheet_repository import (
    NewPartSheet,
    PartSheetRepository,
)
from tests.integration.api.stored_jobs import StoredJobs, read_error_code
from tests.support.sample_part_scores import PartNotes, score_of_parts
from tests.support.sample_scores import (
    score_with_a_short_middle_measure,
    score_with_a_tie_into_a_rest,
    smallest_score,
)
from tests.unit.exporters.music21_reader import read_back_midi

JOBS_URL = "/api/v1/jobs"
UNKNOWN_JOB_ID = "00000000-0000-4000-8000-000000000099"
MIDI_FILE_START = b"MThd"
PDF_FILE_START = b"%PDF-"


@pytest.fixture
def client(app_settings: AppSettings) -> TestClient:
    return TestClient(create_app(settings=app_settings))


def create_reviewed_job(*, stored_jobs: StoredJobs, score: Score) -> Job:
    job = stored_jobs.create_job_ready_for_review(score=score)
    stored_jobs.set_job_state(job=job, state=JobState.REVIEWED)
    return job


def with_a_word_on_every_note(score: Score) -> Score:
    word = Lyric(text="Herr", syllabic=Syllabic.SINGLE)
    part = score.parts[0]
    measure = part.measures[0]
    events = tuple(
        replace(note, lyrics=(word,))
        for event in measure.voices[0].events
        for note in notes_of_event(event)
    )
    new_measure = replace(measure, voices=(replace(measure.voices[0], events=events),))
    return replace(score, parts=(replace(part, measures=(new_measure,)),))


def score_with_a_voice_on_a_second_staff() -> Score:
    score = smallest_score()
    part = score.parts[0]
    measure = part.measures[0]
    second_staff_voice = replace(measure.voices[0], staff_number=2)
    second_staff_measure = replace(measure, voices=(second_staff_voice,))
    return replace(score, parts=(replace(part, measures=(second_staff_measure,)),))


def test_musicxml_export_downloads_the_last_score_version_named_after_the_upload(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    second_version_score = replace(score_with_a_tie_into_a_rest(), title="Second version")
    stored_jobs.save_next_version(job=job, score=second_version_score)
    stored_jobs.set_job_state(job=job, state=JobState.REVIEWED)

    response = client.get(f"{JOBS_URL}/{job.id}/export/musicxml")

    assert response.status_code == HTTPStatus.OK
    assert response.headers["content-type"] == "application/vnd.recordare.musicxml+xml"
    assert response.headers["content-disposition"] == 'attachment; filename="etude.musicxml"'
    assert b"Second version" in response.content


def test_midi_export_downloads_a_midi_file(client: TestClient, stored_jobs: StoredJobs) -> None:
    job = create_reviewed_job(stored_jobs=stored_jobs, score=score_with_a_tie_into_a_rest())

    response = client.get(f"{JOBS_URL}/{job.id}/export/midi")

    assert response.status_code == HTTPStatus.OK
    assert response.headers["content-type"] == "audio/midi"
    assert response.headers["content-disposition"] == 'attachment; filename="etude.mid"'
    assert response.content.startswith(MIDI_FILE_START)


def test_pdf_export_downloads_a_pdf_file(client: TestClient, stored_jobs: StoredJobs) -> None:
    job = create_reviewed_job(stored_jobs=stored_jobs, score=score_with_a_tie_into_a_rest())

    response = client.get(f"{JOBS_URL}/{job.id}/export/pdf")

    assert response.status_code == HTTPStatus.OK
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'attachment; filename="etude.pdf"'
    assert response.content.startswith(PDF_FILE_START)


def test_only_the_pdf_download_marks_a_corrected_bar_nobody_decided_on(
    client: TestClient, stored_jobs: StoredJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    corrected_score = pre_correct_bars(score_with_a_short_middle_measure()).score
    job = create_reviewed_job(stored_jobs=stored_jobs, score=corrected_score)
    engraved: list[bytes] = []

    def keep_musicxml(musicxml: bytes) -> bytes:
        engraved.append(musicxml)
        return PDF_FILE_START

    monkeypatch.setattr(export_service, "pdf_from_musicxml", keep_musicxml)

    client.get(f"{JOBS_URL}/{job.id}/export/pdf")
    musicxml_response = client.get(f"{JOBS_URL}/{job.id}/export/musicxml")

    assert b'color="#C2410C"' in engraved[0]
    assert b'color="#C2410C"' not in musicxml_response.content


def test_export_before_the_review_is_finished_downloads_and_keeps_the_review_open(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())

    response = client.get(f"{JOBS_URL}/{job.id}/export/musicxml")

    assert response.status_code == HTTPStatus.OK
    assert b"<score-partwise" in response.content
    job_response = client.get(f"{JOBS_URL}/{job.id}")
    assert job_response.json()["state"] == JobState.READY_FOR_REVIEW


@pytest.mark.parametrize("state", [JobState.RETRYING_PAGE, JobState.TRANSCRIBING])
def test_export_of_a_job_still_being_read_answers_conflict(
    client: TestClient, stored_jobs: StoredJobs, state: JobState
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    stored_jobs.set_job_state(job=job, state=state)

    response = client.get(f"{JOBS_URL}/{job.id}/export/musicxml")

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.JOB_STATE_CONFLICT


def test_export_of_a_failed_job_answers_conflict(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_with_pages(state=JobState.TRANSCRIBING)
    stored_jobs.fail_job(job)

    response = client.get(f"{JOBS_URL}/{job.id}/export/midi")

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.JOB_STATE_CONFLICT


def test_export_of_an_unknown_job_answers_not_found(client: TestClient) -> None:
    response = client.get(f"{JOBS_URL}/{UNKNOWN_JOB_ID}/export/musicxml")

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert read_error_code(response.content) is ErrorCode.NOT_FOUND


def test_export_in_an_unknown_format_is_an_invalid_request(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = create_reviewed_job(stored_jobs=stored_jobs, score=smallest_score())

    response = client.get(f"{JOBS_URL}/{job.id}/export/abc")

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert read_error_code(response.content) is ErrorCode.INVALID_REQUEST


@pytest.mark.parametrize("export_format", ["musicxml", "midi"])
def test_export_of_a_score_with_a_second_staff_is_downloaded(
    client: TestClient, stored_jobs: StoredJobs, export_format: str
) -> None:
    job = create_reviewed_job(stored_jobs=stored_jobs, score=score_with_a_voice_on_a_second_staff())

    response = client.get(f"{JOBS_URL}/{job.id}/export/{export_format}")

    assert response.status_code == HTTPStatus.OK


def test_midi_export_plays_at_the_configured_tempo_and_sound(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    violin_settings = app_settings.model_copy(update={"midi_tempo": 60, "midi_program": 40})
    client = TestClient(create_app(settings=violin_settings))
    job = create_reviewed_job(stored_jobs=stored_jobs, score=score_with_a_tie_into_a_rest())

    response = client.get(f"{JOBS_URL}/{job.id}/export/midi")

    read_back = read_back_midi(response.content)
    assert read_back.tempos == (60.0,)
    assert set(read_back.midi_programs) == {40}


def test_the_export_takes_words_the_score_lacks_from_a_matched_part_sheet(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    score = score_of_parts(PartNotes(part_id="P1", name="Bass", measures=("CD",)))
    sheet_score = score_as_source(score=with_a_word_on_every_note(score), source_number=2)
    job = create_reviewed_job(stored_jobs=stored_jobs, score=score)
    with stored_jobs.session_factory() as session:
        repository = PartSheetRepository(session=session)
        part_sheet = repository.add_part_sheet(
            NewPartSheet(job_id=job.id, upload_file_name="bass.pdf", pdf_sha256="b" * 64)
        )
        key = PartSheetKey(job_id=job.id, source_number=part_sheet.source_number)
        repository.save_read_score(key=key, score=sheet_score)
        repository.set_matched_part(key=key, part_id=ElementId("P1"))
        session.commit()

    response = client.get(f"{JOBS_URL}/{job.id}/export/musicxml")

    assert response.content.count(b"<text>Herr</text>") == 2

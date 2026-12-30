"""The export routes: a read job as a MusicXML, MIDI or PDF download, and its voice sheets."""

import io
import zipfile
from dataclasses import replace
from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

from app.core.config import AppSettings
from app.domain.jobs.job import JobState
from app.domain.jobs.part_sheet import PartSheetKey
from app.domain.review.corrections.automatic.pre_correction import pre_correct_bars
from app.domain.score.basics.element_id import ElementId
from app.domain.score.instruments.voice_type import VoiceType
from app.domain.score.marks.lyrics import Lyric, Syllabic
from app.domain.score.model.events import notes_of_event
from app.domain.score.model.score import Score
from app.domain.score.model.source_scores import score_as_source
from app.domain.shared.errors import ErrorCode
from app.main import create_app
from app.services.export import export_service
from app.storage.repositories.part_sheet_repository import NewPartSheet, PartSheetRepository
from tests.integration.api.stored_jobs import StoredJobs, read_error_code
from tests.support.sample_part_scores import PartNotes, score_of_parts
from tests.support.sample_scores import (
    score_with_a_short_middle_measure,
    score_with_a_tie_into_a_rest,
    smallest_score,
)

JOBS_URL = "/api/v1/jobs"
MIDI_FILE_START = b"MThd"
PDF_FILE_START = b"%PDF-"


@pytest.fixture
def client(app_settings: AppSettings) -> TestClient:
    return TestClient(create_app(settings=app_settings))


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


def test_musicxml_export_downloads_the_last_score_version_named_after_the_upload(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    second_version_score = replace(score_with_a_tie_into_a_rest(), title="Second version")
    stored_jobs.save_next_version(job=job, score=second_version_score)

    response = client.get(f"{JOBS_URL}/{job.id}/export/musicxml")

    assert response.status_code == HTTPStatus.OK
    assert response.headers["content-type"] == "application/vnd.recordare.musicxml+xml"
    assert response.headers["content-disposition"] == 'attachment; filename="etude.musicxml"'
    assert b"Second version" in response.content


def test_midi_export_downloads_a_midi_file(client: TestClient, stored_jobs: StoredJobs) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())

    response = client.get(f"{JOBS_URL}/{job.id}/export/midi")

    assert response.status_code == HTTPStatus.OK
    assert response.headers["content-type"] == "audio/midi"
    assert response.headers["content-disposition"] == 'attachment; filename="etude.mid"'
    assert response.content.startswith(MIDI_FILE_START)


def test_pdf_export_downloads_a_pdf_file(client: TestClient, stored_jobs: StoredJobs) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())

    response = client.get(f"{JOBS_URL}/{job.id}/export/pdf")

    assert response.status_code == HTTPStatus.OK
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'attachment; filename="etude.pdf"'
    assert response.content.startswith(PDF_FILE_START)


def test_only_the_pdf_download_marks_a_corrected_bar_nobody_decided_on(
    client: TestClient, stored_jobs: StoredJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    corrected_score = pre_correct_bars(score_with_a_short_middle_measure()).score
    job = stored_jobs.create_job_ready_for_review(score=corrected_score)
    engraved: list[bytes] = []

    def keep_musicxml(musicxml: bytes) -> bytes:
        engraved.append(musicxml)
        return PDF_FILE_START

    monkeypatch.setattr(export_service, "pdf_from_musicxml", keep_musicxml)

    client.get(f"{JOBS_URL}/{job.id}/export/pdf")
    musicxml_response = client.get(f"{JOBS_URL}/{job.id}/export/musicxml")

    assert b'color="#C2410C"' in engraved[0]
    assert b'color="#C2410C"' not in musicxml_response.content


def test_export_at_any_time_downloads_and_keeps_the_job_open(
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


def test_the_export_takes_words_the_score_lacks_from_a_matched_part_sheet(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    score = score_of_parts(PartNotes(part_id="P1", name="Bass", measures=("CD",)))
    sheet_score = score_as_source(score=with_a_word_on_every_note(score), source_number=2)
    job = stored_jobs.create_job_ready_for_review(score=score)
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


def test_voice_sheets_download_as_one_pdf_per_voice_in_a_zip(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    score = score_of_parts(
        PartNotes(part_id="P1", name="Soprano", measures=("CD",)),
        PartNotes(part_id="P2", name="Alto", measures=("EF",)),
    )
    job = stored_jobs.create_job_ready_for_review(score=score)

    response = client.get(f"{JOBS_URL}/{job.id}/voice-sheets?part_id=P1&part_id=P2")

    assert response.status_code == HTTPStatus.OK
    assert response.headers["content-disposition"] == (
        'attachment; filename="etude-voice-sheets.zip"'
    )
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.namelist() == ["etude-Soprano.pdf", "etude-Alto.pdf"]
        assert archive.read("etude-Alto.pdf").startswith(PDF_FILE_START)


def test_a_voice_sheet_for_an_unknown_voice_is_not_found(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())

    response = client.get(f"{JOBS_URL}/{job.id}/voice-sheets/P9")

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert read_error_code(response.content) == ErrorCode.NOT_FOUND


def test_a_transposed_export_has_the_new_notes_and_leaves_the_stored_score(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    score = score_of_parts(PartNotes(part_id="P1", name="Soprano", measures=("CC",)))
    job = stored_jobs.create_job_ready_for_review(score=score)

    transposed = client.get(f"{JOBS_URL}/{job.id}/export/musicxml?semitones=2")
    stored = client.get(f"{JOBS_URL}/{job.id}/export/musicxml")

    assert b"<step>D</step>" in transposed.content
    assert b"<step>D</step>" not in stored.content


def test_the_transposition_preview_names_both_keys_and_who_leaves_their_range(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    score = score_of_parts(PartNotes(part_id="P1", name="Soprano", measures=("C",)))
    soprano = replace(score.parts[0], voice_type=VoiceType.SOPRANO)
    job = stored_jobs.create_job_ready_for_review(score=replace(score, parts=(soprano,)))

    response = client.get(f"{JOBS_URL}/{job.id}/transposition?semitones=-6")

    assert response.json() == {
        "key_before": 0,
        "key_after": 6,
        "warnings": ["Soprano goes down to F♯3, below its usual range."],
    }


def test_voice_sheets_include_one_voice_written_for_an_instrument(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    score = score_of_parts(PartNotes(part_id="P1", name="Alto", measures=("CD",)))
    job = stored_jobs.create_job_ready_for_review(score=score)

    response = client.get(
        f"{JOBS_URL}/{job.id}/voice-sheets?part_id=P1&instrument_part_id=P1&instrument=cello"
    )

    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.namelist() == ["etude-Alto.pdf", "etude-Alto-for-cello.pdf"]


@pytest.mark.parametrize("query", ["instrument=cello", "instrument_part_id=P1"])
def test_an_instrument_sheet_needs_both_the_voice_and_the_instrument(
    client: TestClient, stored_jobs: StoredJobs, query: str
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())

    response = client.get(f"{JOBS_URL}/{job.id}/voice-sheets?part_id=P1&{query}")

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert read_error_code(response.content) == ErrorCode.INVALID_REQUEST


def test_a_part_on_two_staves_cannot_be_written_for_another_instrument(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    score = score_of_parts(PartNotes(part_id="P1", name="Organ", measures=("C",)))
    (organ,) = score.parts
    measure = organ.measures[0]
    lower_voice = replace(measure.voices[0], voice_number=2, staff_number=2, events=())
    measure = replace(measure, voices=(*measure.voices, lower_voice))
    score = replace(score, parts=(replace(organ, measures=(measure,)),))
    job = stored_jobs.create_job_ready_for_review(score=score)

    response = client.get(
        f"{JOBS_URL}/{job.id}/voice-sheets?part_id=P1&instrument_part_id=P1&instrument=cello"
    )

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert read_error_code(response.content) == ErrorCode.INVALID_REQUEST

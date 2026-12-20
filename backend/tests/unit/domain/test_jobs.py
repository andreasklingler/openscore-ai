from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID

import pytest

from app.domain.jobs import (
    Job,
    JobFailureReason,
    JobId,
    JobPage,
    JobState,
    PageFailureReason,
    PageStatus,
    require_sha256_hex,
)
from app.domain.validation import InvalidDomainValueError

JOB_ID = JobId(UUID("00000000-0000-4000-8000-000000000001"))
CREATED_AT = datetime(2026, 12, 20, 17, 0, tzinfo=UTC)
PDF_SHA256 = "a" * 64
IMAGE_SHA256 = "b" * 64


def sample_job(*, state: JobState, failure_reason: JobFailureReason | None) -> Job:
    return Job(
        id=JOB_ID,
        upload_file_name="etude.pdf",
        pdf_sha256=PDF_SHA256,
        state=state,
        failure_reason=failure_reason,
        page_count=None,
        tokens_used=0,
        created_at=CREATED_AT,
        updated_at=CREATED_AT,
    )


def sample_page(*, status: PageStatus, failure_reason: PageFailureReason | None) -> JobPage:
    return JobPage(
        job_id=JOB_ID,
        page_number=1,
        image_sha256=IMAGE_SHA256,
        status=status,
        failure_reason=failure_reason,
    )


def test_job_state_values_are_the_stored_names_from_the_spec() -> None:
    state_values = [state.value for state in JobState]

    assert state_values == [
        "uploaded",
        "preparing",
        "transcribing",
        "ready_for_review",
        "retrying_page",
        "reviewed",
        "failed",
    ]


def test_page_status_values_are_the_stored_names_from_the_spec() -> None:
    status_values = [status.value for status in PageStatus]

    assert status_values == ["pending", "reading", "ok", "failed", "retry_queued"]


def test_page_failure_reason_values_are_the_stored_names_from_the_spec() -> None:
    reason_values = [reason.value for reason in PageFailureReason]

    assert reason_values == [
        "refused",
        "invalid_output",
        "budget_exceeded",
        "provider_unavailable",
        "request_rejected",
        "output_truncated",
    ]


def test_job_failure_reason_values_are_the_stored_names_from_the_spec() -> None:
    reason_values = [reason.value for reason in JobFailureReason]

    assert reason_values == [
        "pdf_unreadable",
        "all_pages_failed",
        "no_music_found",
        "internal_error",
    ]


def test_failed_job_keeps_its_failure_reason() -> None:
    job = sample_job(state=JobState.FAILED, failure_reason=JobFailureReason.INTERNAL_ERROR)

    assert job.failure_reason is JobFailureReason.INTERNAL_ERROR


def test_job_rejects_failed_state_without_reason() -> None:
    with pytest.raises(InvalidDomainValueError):
        sample_job(state=JobState.FAILED, failure_reason=None)


def test_job_rejects_failure_reason_while_not_failed() -> None:
    with pytest.raises(InvalidDomainValueError):
        sample_job(state=JobState.UPLOADED, failure_reason=JobFailureReason.PDF_UNREADABLE)


def test_failed_page_keeps_its_failure_reason() -> None:
    page = sample_page(status=PageStatus.FAILED, failure_reason=PageFailureReason.REFUSED)

    assert page.failure_reason is PageFailureReason.REFUSED


def test_page_rejects_failed_status_without_reason() -> None:
    with pytest.raises(InvalidDomainValueError):
        sample_page(status=PageStatus.FAILED, failure_reason=None)


def test_page_rejects_failure_reason_while_not_failed() -> None:
    with pytest.raises(InvalidDomainValueError):
        sample_page(status=PageStatus.OK, failure_reason=PageFailureReason.REFUSED)


def test_job_rejects_zero_page_count() -> None:
    job = sample_job(state=JobState.UPLOADED, failure_reason=None)

    with pytest.raises(InvalidDomainValueError):
        replace(job, page_count=0)


def test_job_rejects_negative_tokens_used() -> None:
    job = sample_job(state=JobState.UPLOADED, failure_reason=None)

    with pytest.raises(InvalidDomainValueError):
        replace(job, tokens_used=-1)


def test_job_rejects_pdf_hash_that_is_not_sha256_hex() -> None:
    job = sample_job(state=JobState.UPLOADED, failure_reason=None)

    with pytest.raises(InvalidDomainValueError):
        replace(job, pdf_sha256="not-a-hash")


def test_page_rejects_page_number_zero() -> None:
    page = sample_page(status=PageStatus.PENDING, failure_reason=None)

    with pytest.raises(InvalidDomainValueError):
        replace(page, page_number=0)


def test_sha256_check_rejects_uppercase_hex() -> None:
    with pytest.raises(InvalidDomainValueError):
        require_sha256_hex(field_name="pdf_sha256", value="A" * 64)

from app.domain.jobs import JobState, PageFailureReason, PageStatus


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

from datetime import UTC, datetime
from uuid import UUID

import pytest

from app.domain.jobs.job import (
    JobFailureReason,
    JobId,
)
from app.domain.jobs.part_sheet import (
    PartSheet,
    PartSheetState,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)

UPLOADED_AT = datetime(2026, 12, 23, 1, 0, tzinfo=UTC)


def part_sheet(
    *, source_number: int, state: PartSheetState, failure_reason: JobFailureReason | None
) -> PartSheet:
    return PartSheet(
        job_id=JobId(UUID(int=1)),
        source_number=source_number,
        upload_file_name="soprano.pdf",
        pdf_sha256="a" * 64,
        state=state,
        failure_reason=failure_reason,
        page_count=None,
        matched_part_id=None,
        recovery_count=0,
        created_at=UPLOADED_AT,
        updated_at=UPLOADED_AT,
    )


def test_source_number_one_is_the_full_score() -> None:
    with pytest.raises(InvalidDomainValueError):
        part_sheet(source_number=1, state=PartSheetState.UPLOADED, failure_reason=None)


def test_a_failed_part_sheet_says_why() -> None:
    with pytest.raises(InvalidDomainValueError):
        part_sheet(source_number=2, state=PartSheetState.FAILED, failure_reason=None)

"""Load the part sheets the user matched to a part, with what was read from them."""

from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    JobId,
)
from app.domain.jobs.part_sheet import (
    PartSheetKey,
)
from app.domain.part_sheets.review_layer import (
    ConfirmedPartSheet,
)
from app.storage.repositories.part_sheet_repository import (
    PartSheetRepository,
)


def load_confirmed_part_sheets(
    *, session: Session, job_id: JobId
) -> tuple[ConfirmedPartSheet, ...]:
    """Return the job's matched sheets that have been read."""
    repository = PartSheetRepository(session=session)
    confirmed: list[ConfirmedPartSheet] = []
    for part_sheet in repository.list_part_sheets(job_id):
        if part_sheet.matched_part_id is None:
            continue
        key = PartSheetKey(job_id=job_id, source_number=part_sheet.source_number)
        sheet_score = repository.get_read_score(key)
        if sheet_score is not None:
            confirmed.append(
                ConfirmedPartSheet(
                    source_number=part_sheet.source_number,
                    name=part_sheet.upload_file_name,
                    part_id=part_sheet.matched_part_id,
                    sheet_score=sheet_score,
                )
            )
    return tuple(confirmed)

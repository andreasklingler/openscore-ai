"""What the transcription stage needs to read one page, shared with the request builder."""

from dataclasses import dataclass, field

from app.domain.jobs.job import (
    JobId,
)
from app.domain.score.basics.provenance import (
    FIRST_PAGE_NUMBER,
)
from app.domain.shared.validation import (
    require_at_least,
)
from app.domain.sheet.layout import (
    PageLayout,
)
from app.domain.sheet.reading_choice import (
    ReadingChoice,
)
from app.domain.sheet.system_selection import (
    SystemToRead,
)
from app.llm.calls.sheet_budget import (
    SheetBudget,
)
from app.llm.transcription.notes.settings import (
    TranscriptionSettings,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class PageTranscriptionRequest:
    """Everything the stage needs to read one page.

    Attributes:
        job_id: The job the page belongs to; logged around each attempt.
        page_number: The page in the uploaded PDF, counted from 1; logged around each attempt.
        page_image_png: The rendered page as PNG. Left out of `repr`, so it never ends up in
            a log.
        settings: Model, parameters and limits.
        budget: The sheet's token budget, asked before and updated after every attempt.
        page_layout: The systems and staves image analysis found, or None to read the page
            without a layout hint.
        reading_choice: What the user confirmed about the staves, or None if the sheet was
            not checked first.
        only_system: The one system to read, or None to read the whole page.
    """

    job_id: JobId
    page_number: int
    page_image_png: bytes = field(repr=False)
    settings: TranscriptionSettings
    budget: SheetBudget
    page_layout: PageLayout | None
    reading_choice: ReadingChoice | None = None
    only_system: SystemToRead | None = None

    def __post_init__(self) -> None:
        """Check that the page number is counted from 1."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )

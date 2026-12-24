"""The two kinds of page reading: the notes alone, or the notes with their marks.

A reading with marks is put together in memory from two AI answers (`marks_merge.py`). Code that
looks only at notes and staves, or converts a page, takes either kind through these functions.
"""

from typing import assert_never

from app.domain.sheet.pages import (
    MultiStaffPage,
)
from app.llm.transcription.conversion.marked_page_conversion import (
    multi_staff_page_from_marked_output,
    voiced_output_of,
)
from app.llm.transcription.conversion.voiced_page_conversion import (
    multi_staff_page_from_voiced_output,
)
from app.llm.transcription.schemas.marked_output_schema import (
    MarkedPageOutput,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    VoicedPageOutput,
)

type PageReading = VoicedPageOutput | MarkedPageOutput
"""What was read on one page."""


def notes_of_reading(reading: PageReading) -> VoicedPageOutput:
    """The reading without any marks, for what only looks at notes and staves."""
    match reading:
        case VoicedPageOutput():
            return reading
        case MarkedPageOutput():
            return voiced_output_of(reading)
        case _:
            assert_never(reading)


def multi_staff_page_from_reading(*, reading: PageReading, page_number: int) -> MultiStaffPage:
    """Convert a reading of either format into a `MultiStaffPage`."""
    match reading:
        case VoicedPageOutput():
            return multi_staff_page_from_voiced_output(output=reading, page_number=page_number)
        case MarkedPageOutput():
            return multi_staff_page_from_marked_output(output=reading, page_number=page_number)
        case _:
            assert_never(reading)

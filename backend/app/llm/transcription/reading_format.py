"""The two formats a page can be read in: notes only, or notes with marks.

`TranscriptionSettings.read_marks` picks the format of a new reading. Notes only (prompt v4,
schema 4) is the default, because asking for the marks in the same answer makes the pitches
less accurate. A stored reading is found again only under the
same setting.
"""

from typing import assert_never

from app.domain.sheet.pages import MultiStaffPage
from app.domain.sheet.reading_choice import ReadingChoice
from app.llm.client import PromptVersion
from app.llm.transcription.marked_output_schema import MARKED_SCHEMA_VERSION, MarkedPageOutput
from app.llm.transcription.marked_page_conversion import (
    multi_staff_page_from_marked_output,
    voiced_output_of,
)
from app.llm.transcription.marked_request import marked_prompt_version
from app.llm.transcription.voiced_output_schema import VOICED_SCHEMA_VERSION, VoicedPageOutput
from app.llm.transcription.voiced_page_conversion import multi_staff_page_from_voiced_output
from app.llm.transcription.voiced_request import voiced_prompt_version

type PageReading = VoicedPageOutput | MarkedPageOutput
"""The validated AI output for one page."""


def prompt_version_of_new_reading(
    *, reading_choice: ReadingChoice | None, read_marks: bool
) -> PromptVersion:
    """Name the prompt files a new reading is asked with."""
    if read_marks:
        return marked_prompt_version(reading_choice=reading_choice)
    return voiced_prompt_version(reading_choice=reading_choice)


def schema_version_of_new_reading(*, read_marks: bool) -> int:
    """The version of the output schema a new reading follows."""
    return MARKED_SCHEMA_VERSION if read_marks else VOICED_SCHEMA_VERSION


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

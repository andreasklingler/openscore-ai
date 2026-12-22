"""Turn the validated AI output for one page of several staves into a `MultiStaffPage`.

The measures, notes and rests are converted by `page_conversion.py`, and laid out in measure
columns by `measure_column_layout.py`. Pure, without I/O. See conversion and assembly in
docs/spec/modules/transcription.md.
"""

from app.domain.pages import MultiStaffPage, PageMetadata
from app.domain.score.provenance import FIRST_PAGE_NUMBER
from app.domain.validation import InvalidDomainValueError
from app.llm.output_model import printed_text_or_none
from app.llm.transcription.measure_column_layout import (
    ReadPage,
    page_systems_from_read_page,
    read_staff_from_output,
)
from app.llm.transcription.multi_staff_output_schema import (
    MultiStaffPageOutput,
    PageMetadataOutput,
    staff_outputs_by_system,
)
from app.llm.transcription.page_conversion import (
    UnconvertibleAiOutputError,
    page_measure_from_output,
)


def require_multi_staff_output_converts(output: MultiStaffPageOutput) -> None:
    """Check that the output converts into a `MultiStaffPage`, without keeping the page.

    The page schema mirrors the score model's rules, so this should always pass. It is checked
    anyway before an AI answer is used or stored: an answer the model rejects must count as
    invalid output (retried, never stored), or one bad answer would block its page for good.

    Raises:
        UnconvertibleAiOutputError: If the score model rejects the output. The message names
            only the error type, never the values, which are sheet contents.
    """
    try:
        multi_staff_page_from_ai_output(output=output, page_number=FIRST_PAGE_NUMBER)
    except InvalidDomainValueError as error:
        message = f"the score model rejects the output ({type(error).__name__})"
        raise UnconvertibleAiOutputError(message) from None


def multi_staff_page_from_ai_output(
    *, output: MultiStaffPageOutput, page_number: int
) -> MultiStaffPage:
    """Convert the AI output for one page into a `MultiStaffPage`.

    Staff k of every system gets the part id `Pk` (v2: part k is the k-th staff of every
    system). Every staff reads one voice, voice 1 on staff 1 of its part. A multi-measure rest
    becomes one measure per measure it stands for, before the columns are counted.

    Args:
        output: The validated AI output for the page.
        page_number: The page in the uploaded PDF, counted from 1.

    Returns:
        The page with its systems from top to bottom.
    """
    systems_of_staff_outputs = staff_outputs_by_system(staves=output.staves)
    read_page = ReadPage(
        page_number=page_number,
        systems=tuple(
            tuple(
                read_staff_from_output(
                    staff_output=staff_output, measure_outputs=staff_output.measures
                )
                for staff_output in staff_outputs
            )
            for staff_outputs in systems_of_staff_outputs
        ),
    )
    return MultiStaffPage(
        page_number=page_number,
        metadata=page_metadata_from_output(output=output),
        systems=page_systems_from_read_page(
            read_page=read_page, convert_measure=page_measure_from_output
        ),
    )


def page_metadata_from_output(*, output: PageMetadataOutput) -> PageMetadata:
    """Take the title, composer and date printed on the page."""
    return PageMetadata(
        title=printed_text_or_none(output.title),
        composer=printed_text_or_none(output.composer),
        date_text=printed_text_or_none(output.date_text),
    )

"""Join the readings of a page's systems into the reading of the whole page. Pure.

A call that reads one system numbers it 1, as the schema wants systems counted from 1, so the
numbers are moved to the system's place here.
"""

import statistics

from app.domain.sheet.layout import (
    SystemLayout,
)
from app.domain.sheet.system_selection import (
    SystemToRead,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    VoicedPageOutput,
)


def shows_the_system_asked_for(*, output: VoicedPageOutput, system: SystemToRead) -> bool:
    """Whether a reading holds the system it was asked for and no other.

    The reading of the last system may also hold further systems below it, which the layout
    missed. Which system was read is told by where its measure boxes are on the page.
    """
    numbers = sorted({staff.system_number for staff in output.staves})
    if not numbers or (len(numbers) > 1 and not system.is_last):
        return False
    centers = [_center_of_system(output=output, number=number) for number in numbers]
    main_center, *extra_centers = centers
    if main_center is None:
        return False
    nearest = min(
        system.page_systems, key=lambda other: _distance(system=other, height=main_center)
    )
    lowest_listed = system.page_systems[-1].box.y1
    return nearest.system_number == system.system_number and all(
        center is not None and center > lowest_listed for center in extra_centers
    )


def _center_of_system(*, output: VoicedPageOutput, number: int) -> float | None:
    """The height in the middle of a system's measure boxes, or None if it has no measure."""
    centers = [
        (measure.box.y0 + measure.box.y1) / 2
        for staff in output.staves
        if staff.system_number == number
        for measure in staff.measures
    ]
    return statistics.median(centers) if centers else None


def merged_page_output(outputs: tuple[VoicedPageOutput, ...]) -> VoicedPageOutput:
    """Join the readings, top system first, and number the systems from the top.

    Title, composer and date are taken from the first reading that has one.
    """
    return VoicedPageOutput(
        title=next((output.title for output in outputs if output.title is not None), None),
        composer=next((output.composer for output in outputs if output.composer is not None), None),
        date_text=next(
            (output.date_text for output in outputs if output.date_text is not None), None
        ),
        staves=tuple(
            staff.model_copy(update={"system_number": staff.system_number + systems_above})
            for systems_above, output in enumerate(outputs)
            for staff in output.staves
        ),
    )


def _distance(*, system: SystemLayout, height: float) -> float:
    """How far a height on the page is from a system's staves."""
    return max(system.box.y0 - height, height - system.box.y1, 0.0)

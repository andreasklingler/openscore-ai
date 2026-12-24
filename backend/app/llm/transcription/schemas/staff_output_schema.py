"""The parts of the page schema about staves: where each stands and what is printed with it.

`voiced_output_schema.py` builds the schema sent to the provider from these models and the
measures of `output_schema.py`. See the output schema in docs/spec/modules/transcription.md.

Class docstrings and field descriptions end up in the JSON schema the model reads.
"""

from collections.abc import Sequence
from itertools import groupby
from typing import Annotated

from pydantic import Field

from app.domain.score.basics.provenance import (
    FIRST_SYSTEM_NUMBER,
)
from app.domain.score.basics.signatures import (
    FIRST_STAFF_NUMBER,
)
from app.domain.shared.validation import (
    require_counted_from_one,
)
from app.llm.calls.output_model import (
    OutputModel,
)

SystemNumber = Annotated[
    int,
    Field(ge=FIRST_SYSTEM_NUMBER, description="The system on the page, 1 for the top one."),
]
StaffNumberInSystem = Annotated[
    int,
    Field(ge=FIRST_STAFF_NUMBER, description="The staff in its system, 1 for the top one."),
]
PrintedText = Annotated[
    str | None, Field(description="The text as printed on this page, or null if not printed.")
]


class StaffHeaderOutput(OutputModel):
    """Where a staff stands and what is printed at its start; the base of the staff models."""

    system_number: SystemNumber
    staff_number: StaffNumberInSystem
    part_label: Annotated[
        str | None,
        Field(
            description="The part name printed at the start of this staff, like Sopran or S., "
            "or null if none is printed."
        ),
    ]


class PageMetadataOutput(OutputModel):
    """The title, composer and date printed on a page; the base of the page models."""

    title: PrintedText
    composer: PrintedText
    date_text: PrintedText


def require_every_staff_position_once(*, staves: Sequence[StaffHeaderOutput]) -> None:
    """Require systems and the staves of each to be numbered 1, 2, ... without gaps or repeats.

    Raises:
        InvalidDomainValueError: If the numbering has a gap or a staff is listed twice.
    """
    systems = staff_outputs_by_system(staves=staves)
    system_numbers = [system_staves[0].system_number for system_staves in systems]
    require_counted_from_one(field_name="system numbers", numbers=system_numbers)
    for system_number, system_staves in zip(system_numbers, systems, strict=True):
        staff_numbers = [staff.staff_number for staff in system_staves]
        require_counted_from_one(
            field_name=f"staff numbers of system {system_number}", numbers=staff_numbers
        )


def staff_outputs_by_system[StaffT: StaffHeaderOutput](
    *, staves: Sequence[StaffT]
) -> tuple[tuple[StaffT, ...], ...]:
    """Group the staves by system: systems from the top, staves from the top in each.

    Args:
        staves: The staves in any order.

    Returns:
        One group per system number that occurs, in ascending order, each sorted by staff number.
    """
    sorted_staves = sorted(staves, key=lambda staff: (staff.system_number, staff.staff_number))
    staves_grouped_by_system = groupby(sorted_staves, key=lambda staff: staff.system_number)
    return tuple(tuple(system_staves) for _, system_staves in staves_grouped_by_system)

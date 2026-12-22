"""What the AI returns for one page of several staves per system: output schema version 3.

Measures, notes and rests are the models of `output_schema.py`; this schema groups the measures
by staff and adds the printed part labels and metadata. See the output schema in
docs/spec/modules/transcription.md. It follows the OpenAI strict-mode rules named there.

Class docstrings and field descriptions end up in the JSON schema the model reads.
"""

from collections.abc import Sequence
from itertools import groupby
from typing import Annotated, Self

from pydantic import Field, model_validator

from app.domain.score.provenance import FIRST_SYSTEM_NUMBER
from app.domain.score.signatures import FIRST_STAFF_NUMBER
from app.domain.validation import require_counted_from_one
from app.llm.client import JsonSchema
from app.llm.output_model import OutputModel
from app.llm.transcription.output_schema import MeasureOutput

MULTI_STAFF_SCHEMA_VERSION = 3
"""Version of this schema. Attached when storing, part of the stored-result key, never asked
from the AI. Any change to the models below, or to `MeasureOutput` and what it holds, needs a
new version."""

MULTI_STAFF_SCHEMA_NAME = "multi_staff_page_transcription"
"""The name the provider shows for the schema."""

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


class StaffOutput(StaffHeaderOutput):
    """One staff of one system, with its measures left to right."""

    measures: tuple[MeasureOutput, ...]


class PageMetadataOutput(OutputModel):
    """The title, composer and date printed on a page; the base of the page models."""

    title: PrintedText
    composer: PrintedText
    date_text: PrintedText


class MultiStaffPageOutput(PageMetadataOutput):
    """Every staff of every system on the page, with the title, composer and date if printed.

    Each staff of each system is listed once. Systems are numbered from 1 at the top, staves
    from 1 at the top of their system.
    """

    staves: tuple[StaffOutput, ...]

    @model_validator(mode="after")
    def _check_every_staff_position_once_without_gaps(self) -> Self:
        """Reject a staff listed twice, and systems or staves skipped in the numbering."""
        require_every_staff_position_once(staves=self.staves)
        return self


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


def multi_staff_page_json_schema() -> JsonSchema:
    """Return the JSON schema of `MultiStaffPageOutput`, as sent to the provider."""
    # Pydantic types the schema as `dict[str, Any]`, but it only emits JSON values.
    return MultiStaffPageOutput.model_json_schema()

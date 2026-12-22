"""What the AI returns for one page of several staves per system: output schema version 3.

Built beside version 2, the v1 pipeline's schema (`output_schema.py`), and not live until the
pipeline switches to parts. Measures, notes and rests are the version 2 models; this schema
groups the measures by staff and adds the printed part labels and metadata. See the output schema in
docs/spec/modules/transcription.md. It follows the same OpenAI strict-mode rules as v1.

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
from the AI. Any change to the models below, or to the version 2 models they hold
(`MeasureOutput` and what it contains), needs a new version."""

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


class StaffOutput(OutputModel):
    """One staff of one system, with its measures left to right."""

    system_number: SystemNumber
    staff_number: StaffNumberInSystem
    part_label: Annotated[
        str | None,
        Field(
            description="The part name printed at the start of this staff, like Sopran or S., "
            "or null if none is printed."
        ),
    ]
    measures: tuple[MeasureOutput, ...]


class MultiStaffPageOutput(OutputModel):
    """Every staff of every system on the page, with the title, composer and date if printed.

    Each staff of each system is listed once. Systems are numbered from 1 at the top, staves
    from 1 at the top of their system.
    """

    title: PrintedText
    composer: PrintedText
    date_text: PrintedText
    staves: tuple[StaffOutput, ...]

    @model_validator(mode="after")
    def _check_every_staff_position_once_without_gaps(self) -> Self:
        """Reject a staff listed twice, and systems or staves skipped in the numbering."""
        systems = staff_outputs_by_system(staves=self.staves)
        system_numbers = [system_staves[0].system_number for system_staves in systems]
        require_counted_from_one(field_name="system numbers", numbers=system_numbers)
        for system_number, system_staves in zip(system_numbers, systems, strict=True):
            staff_numbers = [staff.staff_number for staff in system_staves]
            require_counted_from_one(
                field_name=f"staff numbers of system {system_number}", numbers=staff_numbers
            )
        return self


def staff_outputs_by_system(
    *, staves: Sequence[StaffOutput]
) -> tuple[tuple[StaffOutput, ...], ...]:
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

"""What the AI returns for one page of several staves per system: output schema version 3.

Built beside the v1 schema (`output_schema.py`) and not live until the pipeline switches to
parts. Measures, notes and rests are the v1 models; this schema groups the measures by staff
and adds the printed part labels and metadata. See the output schema in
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
from app.llm.transcription.output_schema import BoundingBoxOutput, MeasureOutput, OutputModel

MULTI_STAFF_SCHEMA_VERSION = 3
"""Version of this schema. Attached when storing, part of the stored-result key, never asked
from the AI. Any change to the models below needs a new version."""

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
    box: Annotated[
        BoundingBoxOutput,
        Field(description="The staff in this system: top to bottom line, left to right end."),
    ]
    measures: tuple[MeasureOutput, ...]


type StaffPosition = tuple[int, int]
"""A staff's place on the page: system number, staff number in the system."""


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
        positions = sorted((staff.system_number, staff.staff_number) for staff in self.staves)
        require_counted_from_one(
            field_name="system numbers", numbers=system_numbers_of(positions=positions)
        )
        for system_number, system_positions in groupby(positions, key=lambda position: position[0]):
            staff_numbers = [staff_number for _, staff_number in system_positions]
            require_counted_from_one(
                field_name=f"staff numbers of system {system_number}", numbers=staff_numbers
            )
        return self


def system_numbers_of(*, positions: Sequence[StaffPosition]) -> list[int]:
    """List each system number of the sorted staff positions once, in order."""
    return [system_number for system_number, _ in groupby(position[0] for position in positions)]


def multi_staff_page_json_schema() -> JsonSchema:
    """Return the JSON schema of `MultiStaffPageOutput`, as sent to the provider."""
    # Pydantic types the schema as `dict[str, Any]`, but it only emits JSON values.
    return MultiStaffPageOutput.model_json_schema()

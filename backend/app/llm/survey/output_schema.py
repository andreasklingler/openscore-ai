"""What the AI returns for the sheet survey: who is on which staff, validated by Pydantic.

See docs/spec/modules/survey.md. It follows the strict-mode rules in
`app/llm/calls/output_model.py`.

Class docstrings and field descriptions end up in the JSON schema the model reads.
"""

from collections.abc import Sequence
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.basics.signatures import (
    FIRST_STAFF_NUMBER,
    Clef,
)
from app.domain.score.instruments.voice_type import (
    VoiceType,
)
from app.domain.shared.validation import (
    require_counted_from_one,
)
from app.domain.sheet.sheet_survey import (
    ALLOWED_PERFORMERS_PER_STAFF,
    FIRST_BRACE_GROUP_NUMBER,
    LyricsLanguage,
    PerformerKind,
    require_adjacent_brace_groups,
)
from app.llm.calls.client import (
    JsonSchema,
)
from app.llm.calls.output_model import (
    OutputModel,
)

SURVEY_SCHEMA_VERSION = 4
"""Version of this schema. Attached when storing, part of the stored-result key, never asked
from the AI. Any change to the models below, or to the enums they use, needs a new version."""

SURVEY_SCHEMA_NAME = "sheet_survey"
"""The name the provider shows for the schema."""

WrittenText = Annotated[
    str | None, Field(description="The text as written on this page, or null if not written.")
]


class VoicePerformerOutput(OutputModel):
    """A sung line."""

    performer_kind: Literal[PerformerKind.VOICE]
    voice_type: Annotated[
        VoiceType | None,
        Field(description="The choir voice, or null for another voice such as a baritone."),
    ]


class InstrumentPerformerOutput(OutputModel):
    """A played line."""

    performer_kind: Literal[PerformerKind.INSTRUMENT]
    # No description: OpenAI's strict mode rejects keywords next to the `$ref` of an enum.
    instrument: Instrument


class UnknownPerformerOutput(OutputModel):
    """A line where nothing shows whether it is sung or played."""

    performer_kind: Literal[PerformerKind.UNKNOWN]


type PerformerOutput = VoicePerformerOutput | InstrumentPerformerOutput | UnknownPerformerOutput


class SurveyStaffOutput(OutputModel):
    """One staff of the first system, with who sings or plays it."""

    staff_number: Annotated[
        int,
        Field(ge=FIRST_STAFF_NUMBER, description="The staff in the system, 1 for the top one."),
    ]
    printed_label: Annotated[
        str | None,
        Field(
            description="The name written at the start of this staff, like Sopran Alt or Orgel, "
            "or null if none is written."
        ),
    ]
    performers: Annotated[
        tuple[PerformerOutput, ...],
        Field(
            min_length=ALLOWED_PERFORMERS_PER_STAFF[0],
            max_length=ALLOWED_PERFORMERS_PER_STAFF[-1],
            description="One entry, or two for a staff shared by two, the upper voice first.",
        ),
    ]
    brace_group: Annotated[
        int | None,
        Field(
            ge=FIRST_BRACE_GROUP_NUMBER,
            description="The same number on all staves joined by one curly brace, 1 for the top "
            "brace, or null for a staff without a curly brace.",
        ),
    ]
    is_pedal: Annotated[bool, Field(description="True for the pedal staff of an organ.")]
    clef: Annotated[
        Clef | None,
        Field(
            description="The clef at the start of this staff, or null if it is missing, unclear "
            "or none of these."
        ),
    ]
    confidence: Annotated[
        float,
        Field(ge=0, le=1, description="How sure you are about the performers, 0 to 1."),
    ]


class SurveyFeaturesOutput(OutputModel):
    """Which kinds of notation the page shows, on any of its systems."""

    has_lyrics: bool
    has_dynamics: bool
    has_two_voices_on_a_staff: bool
    has_chords: bool
    lyrics_language: Annotated[
        LyricsLanguage | None,
        Field(
            description="The language most of the words are in, or null when there are no words "
            "or the language can't be told."
        ),
    ]


class SheetSurveyOutput(OutputModel):
    """Title, composer and date, the staves of the page's first system, and the notation seen.

    Each staff of the first system is listed once, numbered from 1 at the top.
    """

    title: WrittenText
    composer: WrittenText
    date_text: WrittenText
    staves: tuple[SurveyStaffOutput, ...]
    features: SurveyFeaturesOutput

    @model_validator(mode="after")
    def _check_staff_numbers_and_brace_groups(self) -> Self:
        """Reject skipped or repeated staves, and brace groups whose staves are not neighbours."""
        staves_from_top = staff_outputs_from_top(output=self)
        staff_numbers = [staff.staff_number for staff in staves_from_top]
        require_counted_from_one(field_name="staff numbers", numbers=staff_numbers)
        brace_groups = brace_groups_with_pedals_joined(staves_from_top=staves_from_top)
        require_adjacent_brace_groups(brace_groups=brace_groups)
        return self


def staff_outputs_from_top(*, output: SheetSurveyOutput) -> tuple[SurveyStaffOutput, ...]:
    """Sort the staves from the top one to the bottom one; the AI may list them in any order."""
    return tuple(sorted(output.staves, key=lambda staff: staff.staff_number))


def brace_groups_with_pedals_joined(
    *, staves_from_top: Sequence[SurveyStaffOutput]
) -> tuple[int | None, ...]:
    """Return the brace group of every staff, with each organ pedal staff in its organ's group.

    The brace often holds only the staves for the hands. A pedal staff outside it joins the
    group of the staff right above.

    Args:
        staves_from_top: The staves from the top one to the bottom one.

    Returns:
        One brace group per staff, in the same order; None for a staff without one.

    Raises:
        ValueError: If a pedal staff outside a brace has no brace group right above it.
    """
    brace_groups: list[int | None] = []
    brace_group_above: int | None = None
    for staff in staves_from_top:
        brace_group = staff.brace_group
        if staff.is_pedal and brace_group is None:
            if brace_group_above is None:
                message = f"pedal staff {staff.staff_number} has no brace group right above it"
                raise ValueError(message)
            brace_group = brace_group_above
        brace_groups.append(brace_group)
        brace_group_above = brace_group
    return tuple(brace_groups)


def sheet_survey_json_schema() -> JsonSchema:
    """Return the JSON schema of `SheetSurveyOutput`, as sent to the provider."""
    # Pydantic types the schema as `dict[str, Any]`, but it only emits JSON values.
    return SheetSurveyOutput.model_json_schema()

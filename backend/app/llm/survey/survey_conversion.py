"""Turn the validated AI output of the sheet survey into a `SheetSurvey`.

Pure, without I/O. See docs/spec/modules/survey.md.
"""

from typing import assert_never

from app.domain.sheet.pages import (
    PageMetadata,
)
from app.domain.sheet.sheet_survey import (
    SheetSurvey,
    SurveyFeatures,
    SurveyPerformer,
    SurveyStaff,
)
from app.llm.calls.output_model import (
    printed_text_or_none,
)
from app.llm.survey.output_schema import (
    InstrumentPerformerOutput,
    PerformerOutput,
    SheetSurveyOutput,
    SurveyFeaturesOutput,
    SurveyStaffOutput,
    UnknownPerformerOutput,
    VoicePerformerOutput,
    brace_groups_with_pedals_joined,
    staff_outputs_from_top,
)


def sheet_survey_from_output(*, output: SheetSurveyOutput) -> SheetSurvey:
    """Convert the AI output for the surveyed page into a `SheetSurvey`.

    An organ pedal staff outside the brace joins the brace group right above it.

    Args:
        output: The validated AI output. Which page it describes is known to the caller only.

    Returns:
        The survey with its staves from top to bottom.
    """
    staves_from_top = staff_outputs_from_top(output=output)
    brace_groups = brace_groups_with_pedals_joined(staves_from_top=staves_from_top)
    staves = tuple(
        _survey_staff_from_output(staff_output=staff_output, brace_group=brace_group)
        for staff_output, brace_group in zip(staves_from_top, brace_groups, strict=True)
    )
    return SheetSurvey(
        metadata=_page_metadata_from_output(output=output),
        staves=staves,
        features=_features_from_output(features_output=output.features),
    )


def _survey_staff_from_output(
    *, staff_output: SurveyStaffOutput, brace_group: int | None
) -> SurveyStaff:
    """Convert one staff, with the brace group it belongs to."""
    performers = tuple(
        _performer_from_output(performer_output=performer_output)
        for performer_output in staff_output.performers
    )
    return SurveyStaff(
        staff_number=staff_output.staff_number,
        printed_label=printed_text_or_none(staff_output.printed_label),
        performers=performers,
        brace_group=brace_group,
        is_pedal=staff_output.is_pedal,
        clef=staff_output.clef,
        confidence=staff_output.confidence,
    )


def _performer_from_output(*, performer_output: PerformerOutput) -> SurveyPerformer:
    """Convert one performer of a staff."""
    match performer_output:
        case VoicePerformerOutput():
            return SurveyPerformer(
                performer_kind=performer_output.performer_kind,
                voice_type=performer_output.voice_type,
            )
        case InstrumentPerformerOutput():
            return SurveyPerformer(
                performer_kind=performer_output.performer_kind,
                instrument=performer_output.instrument,
            )
        case UnknownPerformerOutput():
            return SurveyPerformer(performer_kind=performer_output.performer_kind)
        case _:
            assert_never(performer_output)


def _page_metadata_from_output(*, output: SheetSurveyOutput) -> PageMetadata:
    """Take the title, composer and date printed on the surveyed page."""
    return PageMetadata(
        title=printed_text_or_none(output.title),
        composer=printed_text_or_none(output.composer),
        date_text=printed_text_or_none(output.date_text),
    )


def _features_from_output(*, features_output: SurveyFeaturesOutput) -> SurveyFeatures:
    """Copy which kinds of notation the page shows.

    A language named for a page without lyrics is dropped.
    """
    return SurveyFeatures(
        has_lyrics=features_output.has_lyrics,
        has_dynamics=features_output.has_dynamics,
        has_two_voices_on_a_staff=features_output.has_two_voices_on_a_staff,
        has_chords=features_output.has_chords,
        lyrics_language=features_output.lyrics_language if features_output.has_lyrics else None,
    )

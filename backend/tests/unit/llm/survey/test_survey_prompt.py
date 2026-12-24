import pytest

from app.llm.calls.client import (
    PromptVersion,
)
from app.llm.calls.prompt_files import (
    load_prompt_instructions,
)
from app.llm.survey.output_schema import (
    SheetSurveyOutput,
    SurveyFeaturesOutput,
    SurveyStaffOutput,
)

SURVEY_PROMPT_VERSION = PromptVersion("survey/v4")


@pytest.mark.parametrize(
    "field_name",
    [
        *SheetSurveyOutput.model_fields,
        *SurveyStaffOutput.model_fields,
        *SurveyFeaturesOutput.model_fields,
        "performer_kind",
        "voice_type",
        "instrument",
    ],
)
def test_prompt_explains_every_output_field(field_name: str) -> None:
    instructions = load_prompt_instructions(prompt_version=SURVEY_PROMPT_VERSION)

    assert f"`{field_name}`" in instructions

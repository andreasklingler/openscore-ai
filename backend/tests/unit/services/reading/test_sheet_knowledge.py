from dataclasses import replace

from app.domain.sheet.sheet_survey import (
    LyricsLanguage,
)
from app.llm.survey.survey_conversion import (
    sheet_survey_from_output,
)
from app.services.reading.sheet_arrangement import (
    SheetKnowledge,
)
from tests.unit.llm.survey.sample_outputs import sample_survey_output, validated_survey


def test_nothing_is_known_about_the_language_of_an_unsurveyed_sheet() -> None:
    assert SheetKnowledge().lyrics_language() is None


def test_the_language_comes_from_the_survey() -> None:
    output = validated_survey(sample_survey_output(staves=[]))
    survey = sheet_survey_from_output(output=output)
    features = replace(survey.features, has_lyrics=True, lyrics_language=LyricsLanguage.LATIN)

    knowledge = SheetKnowledge(survey=replace(survey, features=features))

    assert knowledge.lyrics_language() is LyricsLanguage.LATIN

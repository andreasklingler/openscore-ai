from app.domain.comparison.survey_comparison import (
    SurveyExpectation,
    compare_survey,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.sheet.pages import (
    PageMetadata,
)
from app.domain.sheet.sheet_survey import (
    PerformerKind,
    SheetSurvey,
    SurveyFeatures,
    SurveyPerformer,
    SurveyStaff,
)

VOICE = SurveyPerformer(performer_kind=PerformerKind.VOICE)
PIANO = SurveyPerformer(performer_kind=PerformerKind.INSTRUMENT, instrument=Instrument.PIANO)


def _staff(
    *, number: int, performers: tuple[SurveyPerformer, ...], brace_group: int | None = None
) -> SurveyStaff:
    return SurveyStaff(
        staff_number=number, performers=performers, brace_group=brace_group, confidence=1.0
    )


def _survey(*, title: str | None, staves: tuple[SurveyStaff, ...]) -> SheetSurvey:
    features = SurveyFeatures(
        has_lyrics=False,
        has_dynamics=False,
        has_two_voices_on_a_staff=False,
        has_chords=False,
        lyrics_language=None,
    )
    return SheetSurvey(metadata=PageMetadata(title=title), staves=staves, features=features)


def test_a_piano_on_two_staves_counts_once_and_texts_ignore_case_and_punctuation() -> None:
    survey = _survey(
        title="AVE, verum",
        staves=(
            _staff(number=1, performers=(VOICE, VOICE)),
            _staff(number=2, performers=(PIANO,), brace_group=1),
            _staff(number=3, performers=(PIANO,), brace_group=1),
        ),
    )
    expectation = SurveyExpectation(
        title="Ave verum",
        composer="Mozart",
        performers=(PerformerKind.VOICE, PerformerKind.VOICE, Instrument.PIANO),
    )

    counts = compare_survey(survey=survey, expectation=expectation)

    assert counts.is_title_right is True
    assert counts.is_composer_right is False
    assert (counts.performer_count, counts.found_performer_count) == (3, 3)
    assert counts.extra_performer_count == 0


def test_a_missed_and_a_wrong_performer_are_counted() -> None:
    survey = _survey(title=None, staves=(_staff(number=1, performers=(PIANO,)),))
    expectation = SurveyExpectation(
        title=None, composer=None, performers=(PerformerKind.VOICE, Instrument.ORGAN)
    )

    counts = compare_survey(survey=survey, expectation=expectation)

    assert counts.is_title_right is None
    assert counts.found_performer_count == 0
    assert counts.extra_performer_count == 1


def test_an_unknown_performer_does_not_count_as_a_voice() -> None:
    unknown = SurveyPerformer(performer_kind=PerformerKind.UNKNOWN)
    survey = _survey(title=None, staves=(_staff(number=1, performers=(unknown,)),))
    expectation = SurveyExpectation(title=None, composer=None, performers=(PerformerKind.VOICE,))

    assert compare_survey(survey=survey, expectation=expectation).found_performer_count == 0

import pytest

from app.domain.shared.validation import InvalidDomainValueError
from app.domain.sheet.pages import PageMetadata
from app.domain.sheet.sheet_survey import (
    PerformerKind,
    SheetSurvey,
    SurveyFeatures,
    SurveyPerformer,
    SurveyStaff,
    require_adjacent_brace_groups,
)

UNKNOWN_PERFORMER = SurveyPerformer(performer_kind=PerformerKind.UNKNOWN)
NO_FEATURES = SurveyFeatures(
    has_lyrics=False,
    has_dynamics=False,
    has_two_voices_on_a_staff=False,
    has_chords=False,
    lyrics_language=None,
)


def survey_staff(*, staff_number: int, brace_group: int | None = None) -> SurveyStaff:
    return SurveyStaff(
        staff_number=staff_number,
        performers=(UNKNOWN_PERFORMER,),
        brace_group=brace_group,
        confidence=0.5,
    )


def test_instrument_performer_needs_its_instrument() -> None:
    with pytest.raises(InvalidDomainValueError, match="instrument"):
        SurveyPerformer(performer_kind=PerformerKind.INSTRUMENT)


@pytest.mark.parametrize("performer_count", [0, 3])
def test_staff_holds_one_or_two_performers(performer_count: int) -> None:
    performers = (UNKNOWN_PERFORMER,) * performer_count

    with pytest.raises(InvalidDomainValueError, match="number of performers"):
        SurveyStaff(staff_number=1, performers=performers, confidence=0.5)


def test_survey_with_a_skipped_staff_is_rejected() -> None:
    staves = (survey_staff(staff_number=1), survey_staff(staff_number=3))

    with pytest.raises(InvalidDomainValueError, match="staff numbers"):
        SheetSurvey(metadata=PageMetadata(), staves=staves, features=NO_FEATURES)


def test_brace_group_interrupted_by_another_group_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="brace group 1"):
        require_adjacent_brace_groups(brace_groups=[1, 2, 1])

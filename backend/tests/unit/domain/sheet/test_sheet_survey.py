import pytest

from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.instruments.voice_type import (
    VoiceType,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.domain.sheet.pages import (
    PageMetadata,
)
from app.domain.sheet.sheet_survey import (
    LyricsLanguage,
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


def test_voice_without_a_choir_voice_type_is_allowed() -> None:
    baritone = SurveyPerformer(performer_kind=PerformerKind.VOICE)

    assert baritone.voice_type is None


@pytest.mark.parametrize("performer_kind", [PerformerKind.INSTRUMENT, PerformerKind.UNKNOWN])
def test_voice_type_is_rejected_for_other_kinds(performer_kind: PerformerKind) -> None:
    with pytest.raises(InvalidDomainValueError, match="voice_type"):
        SurveyPerformer(performer_kind=performer_kind, voice_type=VoiceType.ALTO)


@pytest.mark.parametrize("performer_kind", [PerformerKind.VOICE, PerformerKind.UNKNOWN])
def test_instrument_is_rejected_for_other_kinds(performer_kind: PerformerKind) -> None:
    with pytest.raises(InvalidDomainValueError, match="instrument"):
        SurveyPerformer(performer_kind=performer_kind, instrument=Instrument.FLUTE)


def test_instrument_performer_needs_its_instrument() -> None:
    with pytest.raises(InvalidDomainValueError, match="instrument"):
        SurveyPerformer(performer_kind=PerformerKind.INSTRUMENT)


@pytest.mark.parametrize("performer_count", [0, 3])
def test_staff_holds_one_or_two_performers(performer_count: int) -> None:
    performers = (UNKNOWN_PERFORMER,) * performer_count

    with pytest.raises(InvalidDomainValueError, match="number of performers"):
        SurveyStaff(staff_number=1, performers=performers, confidence=0.5)


def test_staff_number_below_one_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="staff_number"):
        survey_staff(staff_number=0)


def test_brace_group_below_one_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="brace_group"):
        survey_staff(staff_number=1, brace_group=0)


def test_pedal_staff_outside_a_brace_group_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="pedal staff 1"):
        SurveyStaff(staff_number=1, performers=(UNKNOWN_PERFORMER,), is_pedal=True, confidence=0.5)


def test_confidence_above_one_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="confidence"):
        SurveyStaff(staff_number=1, performers=(UNKNOWN_PERFORMER,), confidence=1.1)


def test_survey_with_a_skipped_staff_is_rejected() -> None:
    staves = (survey_staff(staff_number=1), survey_staff(staff_number=3))

    with pytest.raises(InvalidDomainValueError, match="staff numbers"):
        SheetSurvey(metadata=PageMetadata(), staves=staves, features=NO_FEATURES)


def test_survey_with_a_split_brace_group_is_rejected() -> None:
    staves = (
        survey_staff(staff_number=1, brace_group=1),
        survey_staff(staff_number=2),
        survey_staff(staff_number=3, brace_group=1),
    )

    with pytest.raises(InvalidDomainValueError, match="brace group 1"):
        SheetSurvey(metadata=PageMetadata(), staves=staves, features=NO_FEATURES)


def test_neighbouring_brace_groups_are_accepted() -> None:
    require_adjacent_brace_groups(brace_groups=[None, 1, 1, 2, 2, None])


def test_brace_group_interrupted_by_another_group_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="brace group 1"):
        require_adjacent_brace_groups(brace_groups=[1, 2, 1])


def test_features_reject_a_lyrics_language_without_lyrics() -> None:
    with pytest.raises(InvalidDomainValueError, match="lyrics_language"):
        SurveyFeatures(
            has_lyrics=False,
            has_dynamics=False,
            has_two_voices_on_a_staff=False,
            has_chords=False,
            lyrics_language=LyricsLanguage.GERMAN,
        )

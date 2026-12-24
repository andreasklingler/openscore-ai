from app.core.config import (
    AppSettings,
)
from app.domain.review.rule_checks.basics.settings import (
    RuleCheckSettings,
)
from app.imaging.notes.note_head_check import (
    NoteHeadCheckSettings,
)
from app.services.review.review_service import (
    ReviewCheckSettings,
    review_check_settings_from_app_settings,
    rule_check_settings_from_app_settings,
)


def test_rule_check_settings_take_the_thresholds_from_the_app_config() -> None:
    app_settings = AppSettings(review_low_confidence_threshold=0.4, review_max_ledger_lines=3)

    rule_check_settings = rule_check_settings_from_app_settings(app_settings)

    assert rule_check_settings == RuleCheckSettings(
        low_confidence_threshold=0.4, max_ledger_lines=3
    )


def test_review_check_settings_take_the_note_head_thresholds_from_the_app_config() -> None:
    app_settings = AppSettings(
        review_note_head_unclear_distance=0.5, review_note_head_wrong_position_distance=0.9
    )

    check_settings = review_check_settings_from_app_settings(app_settings)

    assert check_settings == ReviewCheckSettings(
        rule_checks=RuleCheckSettings(),
        note_head_check=NoteHeadCheckSettings(unclear_distance=0.5, wrong_position_distance=0.9),
    )


def test_switched_off_note_head_check_has_no_settings() -> None:
    app_settings = AppSettings(review_note_head_check_enabled=False)

    check_settings = review_check_settings_from_app_settings(app_settings)

    assert check_settings.note_head_check is None

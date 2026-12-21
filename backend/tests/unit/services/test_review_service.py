from app.core.config import AppSettings
from app.domain.review.rule_checks.settings import RuleCheckSettings
from app.services.review_service import rule_check_settings_from_app_settings


def test_rule_check_settings_take_the_thresholds_from_the_app_config() -> None:
    app_settings = AppSettings(review_low_confidence_threshold=0.4, review_max_ledger_lines=3)

    rule_check_settings = rule_check_settings_from_app_settings(app_settings)

    assert rule_check_settings == RuleCheckSettings(
        low_confidence_threshold=0.4, max_ledger_lines=3
    )

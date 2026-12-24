import pytest

from app.domain.review.rule_checks.basics.settings import (
    RuleCheckSettings,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)


def test_default_settings_use_the_spec_thresholds() -> None:
    settings = RuleCheckSettings()

    assert settings.low_confidence_threshold == 0.6
    assert settings.max_ledger_lines == 5


def test_settings_reject_a_threshold_above_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="low_confidence_threshold"):
        RuleCheckSettings(low_confidence_threshold=1.5)


def test_settings_reject_a_negative_ledger_line_limit() -> None:
    with pytest.raises(InvalidDomainValueError, match="max_ledger_lines"):
        RuleCheckSettings(max_ledger_lines=-1)

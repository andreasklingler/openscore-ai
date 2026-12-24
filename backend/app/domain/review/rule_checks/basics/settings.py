"""Thresholds of the rule checks. The review service builds them from the app config."""

from dataclasses import dataclass

from app.domain.shared.validation import (
    require_at_least,
    require_fraction_of_one,
)

DEFAULT_LOW_CONFIDENCE_THRESHOLD = 0.6
"""First guess, to be tuned on the evaluation set."""

DEFAULT_MAX_LEDGER_LINES = 5
"""First guess, to be tuned on the evaluation set."""

MINIMUM_MAX_LEDGER_LINES = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleCheckSettings:
    """The thresholds the rule checks use.

    Attributes:
        low_confidence_threshold: A note, rest or measure whose confidence is below this,
            0 to 1, is reported as hard to read.
        max_ledger_lines: A note that needs more ledger lines than this, above or below the
            staff, is reported as an unlikely pitch. Instrument parts may use twice as many.
        alignment_tolerance: How far apart, as a share of the page width, notes that sound
            together may be printed; `None` switches the alignment check off.
    """

    low_confidence_threshold: float = DEFAULT_LOW_CONFIDENCE_THRESHOLD
    max_ledger_lines: int = DEFAULT_MAX_LEDGER_LINES
    alignment_tolerance: float | None = None

    def __post_init__(self) -> None:
        """Check that the threshold is between 0 and 1 and the ledger line limit not negative."""
        require_fraction_of_one(
            field_name="low_confidence_threshold", value=self.low_confidence_threshold
        )
        if self.alignment_tolerance is not None:
            require_fraction_of_one(
                field_name="alignment_tolerance", value=self.alignment_tolerance
            )
        require_at_least(
            field_name="max_ledger_lines",
            value=self.max_ledger_lines,
            minimum=MINIMUM_MAX_LEDGER_LINES,
        )

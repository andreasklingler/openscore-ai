"""The review layer that runs every rule check on a score.

Adding a check means one new module with its `check_<name>` function and tests, and one line in
`ALL_RULE_CHECKS`.
"""

from collections.abc import Callable
from dataclasses import dataclass

from app.domain.review.issues import ReviewIssue
from app.domain.review.rule_checks.check_context import CheckContext, build_check_context
from app.domain.review.rule_checks.crossing_voices import check_crossing_voices
from app.domain.review.rule_checks.extreme_pitch import check_extreme_pitch
from app.domain.review.rule_checks.low_confidence import check_low_confidence
from app.domain.review.rule_checks.measure_duration import check_measure_duration
from app.domain.review.rule_checks.missing_start_signatures import (
    check_missing_start_signatures,
)
from app.domain.review.rule_checks.page_break_signatures import check_page_break_signatures
from app.domain.review.rule_checks.rehearsal_order import check_rehearsal_order
from app.domain.review.rule_checks.settings import RuleCheckSettings
from app.domain.review.rule_checks.spanner_ends import check_spanner_ends
from app.domain.review.rule_checks.tie_target import check_tie_target
from app.domain.review.rule_checks.voice_clef import check_voice_clef
from app.domain.score.score import Score

RULE_CHECK_LAYER_NAME = "rule_checks"

type RuleCheck = Callable[[CheckContext], tuple[ReviewIssue, ...]]
"""A pure function that reads the context and returns the issues it found."""

ALL_RULE_CHECKS: tuple[RuleCheck, ...] = (
    check_low_confidence,
    check_measure_duration,
    check_tie_target,
    check_missing_start_signatures,
    check_page_break_signatures,
    check_extreme_pitch,
    check_voice_clef,
    check_spanner_ends,
    check_rehearsal_order,
    check_crossing_voices,
)
"""Every rule check, in the order they run. The review service sorts the issues afterwards."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleCheckLayer:
    """Runs every rule check. Implements the `ReviewLayer` protocol.

    Built per review run, like every layer, so the run's input goes into the constructor.

    Attributes:
        settings: The thresholds to check against.
        failed_page_numbers: Pages of this job that could not be read.
    """

    settings: RuleCheckSettings
    failed_page_numbers: frozenset[int]

    @property
    def name(self) -> str:
        """The layer's name for logs and metrics: `rule_checks`."""
        return RULE_CHECK_LAYER_NAME

    async def run(self, score: Score) -> tuple[ReviewIssue, ...]:
        """Build the views once, then run every rule check on the score.

        Args:
            score: The score to check. It is not changed.

        Returns:
            The issues of all checks, grouped by check.
        """
        context = build_check_context(
            score=score, settings=self.settings, failed_page_numbers=self.failed_page_numbers
        )
        issues: list[ReviewIssue] = []
        for rule_check in ALL_RULE_CHECKS:
            issues.extend(rule_check(context))
        return tuple(issues)

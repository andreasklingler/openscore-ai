"""The review layer that runs every rule check on a score.

Adding a check means one new module with its `check_<name>` function and tests, and one line in
`ALL_RULE_CHECKS`.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace

from app.domain.review.model.issues.review_issue import ReviewIssue
from app.domain.review.rule_checks.basics.check_context import CheckContext, build_check_context
from app.domain.review.rule_checks.basics.settings import RuleCheckSettings
from app.domain.review.rule_checks.marks.broken_words import check_broken_words
from app.domain.review.rule_checks.marks.odd_dynamic import check_odd_dynamic
from app.domain.review.rule_checks.marks.slurred_syllable import check_slurred_syllable
from app.domain.review.rule_checks.pitch.crossing_voices import check_crossing_voices
from app.domain.review.rule_checks.pitch.extreme_pitch import check_extreme_pitch
from app.domain.review.rule_checks.pitch.low_confidence import check_low_confidence
from app.domain.review.rule_checks.pitch.note_alignment import check_note_alignment
from app.domain.review.rule_checks.pitch.tie_target import check_tie_target
from app.domain.review.rule_checks.pitch.voice_clef import check_voice_clef
from app.domain.review.rule_checks.rhythm.measure_count import check_measure_count
from app.domain.review.rule_checks.rhythm.measure_duration import check_measure_duration
from app.domain.review.rule_checks.structure.jump_targets import check_jump_targets
from app.domain.review.rule_checks.structure.missing_start_signatures import (
    check_missing_start_signatures,
)
from app.domain.review.rule_checks.structure.page_break_signatures import (
    check_page_break_signatures,
)
from app.domain.review.rule_checks.structure.part_signatures import check_part_signatures
from app.domain.review.rule_checks.structure.rehearsal_order import check_rehearsal_order
from app.domain.review.rule_checks.structure.spanner_ends import check_spanner_ends
from app.domain.score.model.score import Score
from app.domain.sheet.layout import PageLayout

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
    check_jump_targets,
    check_crossing_voices,
    check_part_signatures,
    check_measure_count,
    check_note_alignment,
    check_broken_words,
    check_slurred_syllable,
    check_odd_dynamic,
)
"""Every rule check, in the order they run. The review service sorts the issues afterwards."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleCheckLayer:
    """Runs every rule check. Implements the `ReviewLayer` protocol.

    Built per review run, like every layer, so the run's input goes into the constructor.

    Attributes:
        settings: The thresholds to check against.
        failed_page_numbers: Pages of this job that could not be read.
        page_layouts: The stored page layouts, by page number.
    """

    settings: RuleCheckSettings
    failed_page_numbers: frozenset[int]
    page_layouts: Mapping[int, PageLayout] = field(default_factory=dict[int, PageLayout])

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
        context = replace(context, page_layouts=self.page_layouts)
        issues: list[ReviewIssue] = []
        for rule_check in ALL_RULE_CHECKS:
            issues.extend(rule_check(context))
        return tuple(issues)

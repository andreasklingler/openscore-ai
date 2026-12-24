"""What every rule check reads: the score, the settings, the failed pages and the views per part.

The views are built once per check run and shared by all checks. Score-level checks, such
as parts that disagree, read all the parts from it.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from app.domain.review.rule_checks.basics.settings import (
    RuleCheckSettings,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from app.domain.score.views.effective_signatures import (
    EffectiveSignatures,
    effective_signatures,
)
from app.domain.score.views.timed_events import (
    TimedVoiceLine,
    timed_events,
)
from app.domain.sheet.layout import (
    PageLayout,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class PartViews:
    """One part with the views derived from it.

    Attributes:
        part: The part itself.
        signatures_per_measure: The signs in force at each measure; entry `i` belongs to
            measure index `i`.
        voice_lines: Every voice line of the part with its events placed in time.
    """

    part: Part
    signatures_per_measure: tuple[EffectiveSignatures, ...]
    voice_lines: tuple[TimedVoiceLine, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckContext:
    """Everything a rule check reads.

    Attributes:
        score: The score to check.
        settings: The thresholds to check against.
        failed_page_numbers: Pages that could not be read. Ties and page breaks next to one of
            them are not checked, because what the missing page held is unknown.
        part_views: One `PartViews` per part, in score order.
        page_layouts: What image analysis found on each page, by page number; empty where
            the checks run without it.
    """

    score: Score
    settings: RuleCheckSettings
    failed_page_numbers: frozenset[int]
    part_views: tuple[PartViews, ...]
    page_layouts: Mapping[int, PageLayout] = field(default_factory=dict[int, PageLayout])

    def has_failed_page_between(
        self, *, earlier_page_number: int, later_page_number: int | None
    ) -> bool:
        """Tell whether a failed page lies between two pages.

        Args:
            earlier_page_number: The page where something starts, e.g. a tied note.
            later_page_number: The page where it ends, or `None` when nothing follows in the
                score; then any failed page after the earlier page counts.

        Returns:
            Whether a failed page number lies strictly between the two pages.
        """
        for failed_page_number in self.failed_page_numbers:
            is_after_earlier_page = failed_page_number > earlier_page_number
            is_before_later_page = (
                later_page_number is None or failed_page_number < later_page_number
            )
            if is_after_earlier_page and is_before_later_page:
                return True
        return False


def build_check_context(
    *, score: Score, settings: RuleCheckSettings, failed_page_numbers: frozenset[int]
) -> CheckContext:
    """Build the views of every part once, for all checks of one run.

    Args:
        score: The score to check.
        settings: The thresholds to check against.
        failed_page_numbers: Pages that could not be read.

    Returns:
        The context every check reads.
    """
    part_views = tuple(part_views_of(part) for part in score.parts)
    return CheckContext(
        score=score,
        settings=settings,
        failed_page_numbers=failed_page_numbers,
        part_views=part_views,
    )


def part_views_of(part: Part) -> PartViews:
    """One part with the signs in force and its voice lines."""
    signatures_per_measure = effective_signatures(part)
    voice_lines = timed_events(part)
    return PartViews(
        part=part, signatures_per_measure=signatures_per_measure, voice_lines=voice_lines
    )

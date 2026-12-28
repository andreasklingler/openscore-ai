"""The thresholds and switches of the checks, taken from the app config."""

from dataclasses import dataclass

from app.core.config import AppSettings
from app.domain.review.rule_checks.basics.settings import RuleCheckSettings
from app.imaging.notes.note_head_check import NoteHeadCheckSettings


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewCheckSettings:
    """How the review checks a score.

    Attributes:
        rule_checks: The rule check thresholds.
        note_head_check: When a measured note head is flagged, or None to switch the note head
            check off.
        max_cases: The most cases the user is asked; None for no limit.
    """

    rule_checks: RuleCheckSettings
    note_head_check: NoteHeadCheckSettings | None
    max_cases: int | None = None


def rule_check_settings_from_app_settings(settings: AppSettings) -> RuleCheckSettings:
    """Take the rule check thresholds from the app config."""
    return RuleCheckSettings(
        low_confidence_threshold=settings.review_low_confidence_threshold,
        max_ledger_lines=settings.review_max_ledger_lines,
        alignment_tolerance=settings.review_alignment_tolerance,
    )


def note_head_check_settings_from_app_settings(
    settings: AppSettings,
) -> NoteHeadCheckSettings | None:
    """Take the note head check thresholds from the app config; None if it is switched off."""
    if not settings.review_note_head_check_enabled:
        return None
    return NoteHeadCheckSettings(
        unclear_distance=settings.review_note_head_unclear_distance,
        wrong_position_distance=settings.review_note_head_wrong_position_distance,
    )


def review_check_settings_from_app_settings(settings: AppSettings) -> ReviewCheckSettings:
    """Take every review check setting from the app config."""
    return ReviewCheckSettings(
        rule_checks=rule_check_settings_from_app_settings(settings),
        note_head_check=note_head_check_settings_from_app_settings(settings),
        max_cases=settings.review_ai_max_cases if settings.review_ai_solving_enabled else None,
    )

"""Check: the clef must fit who sings the part; a bass clef in a soprano part is suspicious."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue
from app.domain.review.rule_checks.basics.check_context import CheckContext, PartViews
from app.domain.review.rule_checks.basics.descriptions import describe_clef
from app.domain.score.basics.score_position import MEASURE_START, ScorePosition
from app.domain.score.basics.signatures import FIRST_STAFF_NUMBER, Clef
from app.domain.score.instruments.voice_type import VoiceType
from app.domain.score.model.measure import Measure
from app.domain.score.model.part_voice_types import voice_types_of_part

VOICE_CLEF_CHECK_NAME = "voice_clef"
VOICE_CLEF_FINDING_KEY = "clef"

PLAUSIBLE_CLEFS: Mapping[VoiceType, frozenset[Clef]] = MappingProxyType(
    {
        VoiceType.SOPRANO: frozenset({Clef.TREBLE}),
        VoiceType.ALTO: frozenset({Clef.TREBLE, Clef.ALTO}),
        VoiceType.TENOR: frozenset({Clef.TREBLE_OCTAVE_DOWN, Clef.TREBLE, Clef.TENOR, Clef.BASS}),
        VoiceType.BASS: frozenset({Clef.BASS}),
    }
)
"""The clefs each voice is usually written in. A tenor is also often written in a plain treble
clef (the octave is implied), or shares a bass staff with the bass."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _ClefChange:
    """A measure where another clef comes into force.

    Attributes:
        measure: The first measure with the clef.
        clef: The clef in force from there on.
    """

    measure: Measure
    clef: Clef


def check_voice_clef(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find measures where a clef comes into force that suits none of the part's voices.

    Only the first staff is checked, as voices are written on one staff. A wrong clef is
    reported once, where it starts, not again where it is only repeated. A staff shared by
    several voices is fine if the clef suits one of them. No fix is offered: changing the
    printed clef would not change the pitches already read.

    Args:
        context: The score, settings and views to check.

    Returns:
        One measure issue per start of an implausible clef.
    """
    issues: list[ReviewIssue] = []
    for part_views in context.part_views:
        issues.extend(_unusual_clef_issues(part_views))
    return tuple(issues)


def _unusual_clef_issues(part_views: PartViews) -> list[ReviewIssue]:
    """A clef is unusual if it suits none of the voices that sing the part."""
    voice_types = voice_types_of_part(part_views.part)
    if not voice_types:
        return []
    issues: list[ReviewIssue] = []
    for clef_change in _clef_changes(part_views):
        suits_a_voice = any(
            clef_change.clef in PLAUSIBLE_CLEFS[voice_type] for voice_type in voice_types
        )
        if not suits_a_voice:
            issues.append(_clef_issue(clef_change=clef_change, voice_types=voice_types))
    return issues


def _clef_changes(part_views: PartViews) -> list[_ClefChange]:
    """Return each measure where another clef comes into force on the first staff."""
    changes: list[_ClefChange] = []
    clef_before: Clef | None = None
    for measure, signatures in zip(
        part_views.part.measures, part_views.signatures_per_measure, strict=True
    ):
        clef = signatures.clef_on_staff(FIRST_STAFF_NUMBER)
        if clef is not None and clef != clef_before:
            changes.append(_ClefChange(measure=measure, clef=clef))
        clef_before = clef
    return changes


def _clef_issue(*, clef_change: _ClefChange, voice_types: tuple[VoiceType, ...]) -> ReviewIssue:
    measure = clef_change.measure
    issue_id = issue_id_for_element(
        check_name=VOICE_CLEF_CHECK_NAME,
        target_id=measure.element_id,
        finding_key=VOICE_CLEF_FINDING_KEY,
    )
    clef_words = _with_article(describe_clef(clef_change.clef))
    # Two voices of one type (first and second soprano) name it once.
    singers = _with_article(" and ".join(dict.fromkeys(voice_types)))
    message = f"{clef_words.capitalize()} is unusual for {singers} part. Please check the clef."
    measure_start = ScorePosition(measure_index=measure.index, offset=MEASURE_START)
    return ReviewIssue(
        issue_id=issue_id,
        check_name=VOICE_CLEF_CHECK_NAME,
        level=IssueLevel.MEASURE,
        target_id=measure.element_id,
        page_number=measure.provenance.page_number,
        position=measure_start,
        message=message,
    )


def _with_article(words: str) -> str:
    """Put `a` or `an` before clef or voice words, e.g. `an alto clef`."""
    article = "an" if words.startswith("a") else "a"
    return f"{article} {words}"

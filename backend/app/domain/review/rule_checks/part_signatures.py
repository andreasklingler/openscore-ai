"""Check: all parts must be in the same time signature, and all sung parts in the same key.

What sounds together is written in one time and one key, so a part that differs was most likely
misread. Instrument parts are left out of the key comparison, because a transposing instrument
is written in another key.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.review.issue_id import issue_id_for_element
from app.domain.review.issues import IssueLevel, ReviewIssue
from app.domain.review.rule_checks.check_context import CheckContext, PartViews
from app.domain.review.rule_checks.descriptions import (
    describe_key_signature,
    describe_time_signature,
)
from app.domain.score.score_position import MEASURE_START, ScorePosition
from app.domain.score.signatures import KeySignature, TimeSignature

PART_SIGNATURES_CHECK_NAME = "part_signatures"
TIME_FINDING_KEY = "time"
KEY_FINDING_KEY = "key"


@dataclass(frozen=True, slots=True, kw_only=True)
class _Disagreement:
    """The first measure of a run where one part's signature differs from the others'.

    Attributes:
        part_views: The part that differs from most parts, the lowest one where it is a tie.
        measure_index: The measure where the parts start to differ.
        finding_key: `time` or `key`.
        message: What differs, for the user.
    """

    part_views: PartViews
    measure_index: int
    finding_key: str
    message: str


@dataclass(frozen=True, slots=True, kw_only=True)
class _Start[SignatureT: (TimeSignature, KeySignature)]:
    """A measure from which one part's signature differs from the usual one.

    Attributes:
        measure_index: The measure.
        part_index: The differing part, among the parts compared.
        signature: What that part has in force.
        usual_signature: What most parts have in force.
    """

    measure_index: int
    part_index: int
    signature: SignatureT
    usual_signature: SignatureT


def check_part_signatures(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find measures where the parts start to disagree about the time or key signature.

    A part without a signature in force yet is not compared. A disagreement that goes on over
    several measures is reported once, where it starts, and again only where a part starts to
    differ in another way. No fix is offered: which part is right
    is not known.

    Args:
        context: The score, settings and views to check.

    Returns:
        One measure issue per start of a disagreement, with finding key `time` or `key`.
    """
    sung_parts = [views for views in context.part_views if views.part.instrument is None]
    disagreements = [
        *_time_disagreements(context.part_views),
        *_key_disagreements(sung_parts),
    ]
    return tuple(_disagreement_issue(disagreement) for disagreement in disagreements)


def _time_disagreements(parts: Sequence[PartViews]) -> list[_Disagreement]:
    signatures_per_part = [
        [signatures.time_signature for signatures in views.signatures_per_measure]
        for views in parts
    ]
    disagreements: list[_Disagreement] = []
    for start in _starts(signatures_per_part):
        part_views = parts[start.part_index]
        part_time = describe_time_signature(start.signature)
        usual_time = describe_time_signature(start.usual_signature)
        message = (
            f"{part_views.part.name} is in {part_time} time here, "
            f"but other parts are in {usual_time}."
        )
        disagreements.append(
            _Disagreement(
                part_views=part_views,
                measure_index=start.measure_index,
                finding_key=TIME_FINDING_KEY,
                message=message,
            )
        )
    return disagreements


def _key_disagreements(parts: Sequence[PartViews]) -> list[_Disagreement]:
    signatures_per_part = [
        [signatures.key_signature for signatures in views.signatures_per_measure] for views in parts
    ]
    disagreements: list[_Disagreement] = []
    for start in _starts(signatures_per_part):
        part_views = parts[start.part_index]
        message = (
            f"{part_views.part.name} has a key signature of "
            f"{describe_key_signature(start.signature)} here, but other parts have "
            f"{describe_key_signature(start.usual_signature)}."
        )
        disagreements.append(
            _Disagreement(
                part_views=part_views,
                measure_index=start.measure_index,
                finding_key=KEY_FINDING_KEY,
                message=message,
            )
        )
    return disagreements


def _starts[SignatureT: (TimeSignature, KeySignature)](
    signatures_per_part: Sequence[Sequence[SignatureT | None]],
) -> list[_Start[SignatureT]]:
    """Where the parts start to differ, or start to differ in another way than before."""
    starts: list[_Start[SignatureT]] = []
    differing_before: set[tuple[int, SignatureT]] = set()
    for measure_index, signatures in enumerate(zip(*signatures_per_part, strict=True)):
        present = [signature for signature in signatures if signature is not None]
        if len(set(present)) <= 1:
            differing_before = set()
            continue
        usual_signature = Counter(present).most_common(1)[0][0]
        differing = {
            (part_index, signature)
            for part_index, signature in enumerate(signatures)
            if signature is not None and signature != usual_signature
        }
        newly_differing = differing - differing_before
        if newly_differing:
            part_index, signature = max(newly_differing, key=lambda entry: entry[0])
            starts.append(
                _Start(
                    measure_index=measure_index,
                    part_index=part_index,
                    signature=signature,
                    usual_signature=usual_signature,
                )
            )
        differing_before = differing
    return starts


def _disagreement_issue(disagreement: _Disagreement) -> ReviewIssue:
    measure = disagreement.part_views.part.measures[disagreement.measure_index]
    issue_id = issue_id_for_element(
        check_name=PART_SIGNATURES_CHECK_NAME,
        target_id=measure.element_id,
        finding_key=disagreement.finding_key,
    )
    measure_start = ScorePosition(measure_index=measure.index, offset=MEASURE_START)
    return ReviewIssue(
        issue_id=issue_id,
        check_name=PART_SIGNATURES_CHECK_NAME,
        level=IssueLevel.MEASURE,
        target_id=measure.element_id,
        page_number=measure.provenance.page_number,
        position=measure_start,
        message=disagreement.message,
    )

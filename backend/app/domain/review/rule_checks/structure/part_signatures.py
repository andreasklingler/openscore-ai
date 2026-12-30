"""Check: all parts must be in the same time signature, and all sung parts in the same key.

What sounds together is written in one time and one key, so a part that differs was most likely
misread. A transposing instrument is compared by the key that sounds. Other instrument parts are
left out of the key comparison, because they may transpose without it being known.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue
from app.domain.review.rule_checks.basics.check_context import CheckContext, PartViews
from app.domain.review.rule_checks.basics.descriptions import (
    describe_key_signature,
    describe_time_signature,
)
from app.domain.score.basics.instrument import Instrument
from app.domain.score.basics.score_position import MEASURE_START, ScorePosition
from app.domain.score.basics.signatures import KeySignature, TimeSignature
from app.domain.score.instruments.transposition import fifths_shift

PART_SIGNATURES_CHECK_NAME = "part_signatures"
TIME_FINDING_KEY = "time"
KEY_FINDING_KEY = "key"

INSTRUMENTS_WRITTEN_WITHOUT_A_KEY = frozenset({Instrument.HORN, Instrument.TRUMPET})
"""Often written with no key signature at all, whatever key sounds."""

_FIFTHS_IN_A_CIRCLE = 12
_MOST_FIFTHS = 7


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
    keyed_parts = [views for views in context.part_views if _has_comparable_key(views)]
    disagreements = [
        *_time_disagreements(context.part_views),
        *_key_disagreements(keyed_parts),
    ]
    return tuple(_disagreement_issue(disagreement) for disagreement in disagreements)


def _has_comparable_key(views: PartViews) -> bool:
    """An instrument's key is compared only if its transposition is known."""
    return views.part.instrument is None or views.part.transposition is not None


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
    signatures_per_part = _sounding_keys(parts)
    disagreements: list[_Disagreement] = []
    for start in _starts(signatures_per_part):
        part_views = parts[start.part_index]
        wording = (
            "has a key signature of"
            if part_views.part.transposition is None
            else "is transposing, and sounds in a key of"
        )
        message = (
            f"{part_views.part.name} {wording} "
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


def _sounding_keys(parts: Sequence[PartViews]) -> list[list[KeySignature | None]]:
    """The key each part sounds in at each measure; None where there is nothing to compare.

    Keys that sound the same, such as 6 sharps and 6 flats, are taken as one: that of the
    first part with a key, parts that do not transpose first.
    """
    keys_per_part = [_sounding_keys_of_part(views) for views in parts]
    reference_keys = _reference_keys(parts=parts, keys_per_part=keys_per_part)
    return [_spelled_like_all(keys=keys, references=reference_keys) for keys in keys_per_part]


def _sounding_keys_of_part(views: PartViews) -> list[KeySignature | None]:
    return [
        _sounding_key(views=views, key=signatures.key_signature)
        for signatures in views.signatures_per_measure
    ]


def _reference_keys(
    *, parts: Sequence[PartViews], keys_per_part: list[list[KeySignature | None]]
) -> list[KeySignature | None]:
    """Per measure, the first key there is, asking the parts that do not transpose first."""
    parts_with_keys = sorted(
        zip(parts, keys_per_part, strict=True),
        key=lambda entry: entry[0].part.transposition is not None,
    )
    keys_in_asking_order = [keys for _, keys in parts_with_keys]
    return [_first_key(keys) for keys in zip(*keys_in_asking_order, strict=True)]


def _first_key(keys: Sequence[KeySignature | None]) -> KeySignature | None:
    return next((key for key in keys if key is not None), None)


def _spelled_like_all(
    *, keys: list[KeySignature | None], references: list[KeySignature | None]
) -> list[KeySignature | None]:
    return [
        _spelled_like(key=key, reference=reference)
        for key, reference in zip(keys, references, strict=True)
    ]


def _sounding_key(*, views: PartViews, key: KeySignature | None) -> KeySignature | None:
    part = views.part
    if key is None or part.transposition is None:
        return key
    if key.fifths == 0 and part.instrument in INSTRUMENTS_WRITTEN_WITHOUT_A_KEY:
        return None
    fifths = key.fifths + fifths_shift(part.transposition)
    return replace(key, fifths=_within_the_circle(fifths))


def _within_the_circle(fifths: int) -> int:
    """A key past seven sharps or flats is the same as one on the other side of the circle."""
    while fifths > _MOST_FIFTHS:
        fifths -= _FIFTHS_IN_A_CIRCLE
    while fifths < -_MOST_FIFTHS:
        fifths += _FIFTHS_IN_A_CIRCLE
    return fifths


def _spelled_like(
    *, key: KeySignature | None, reference: KeySignature | None
) -> KeySignature | None:
    if key is None or reference is None:
        return key
    is_same_sound = abs(key.fifths - reference.fifths) == _FIFTHS_IN_A_CIRCLE
    return reference if is_same_sound else key


def _starts[SignatureT: (TimeSignature, KeySignature)](
    signatures_per_part: Sequence[Sequence[SignatureT | None]],
) -> list[_Start[SignatureT]]:
    """A disagreement is reported where a part starts to differ, or differs in a new way."""
    starts: list[_Start[SignatureT]] = []
    differing_before: set[tuple[int, SignatureT]] = set()
    for measure_index, signatures in enumerate(zip(*signatures_per_part, strict=True)):
        differing = _differing_parts(signatures)
        newly_differing = differing - differing_before
        if newly_differing:
            part_index, signature = max(newly_differing, key=lambda entry: entry[0])
            starts.append(
                _Start(
                    measure_index=measure_index,
                    part_index=part_index,
                    signature=signature,
                    usual_signature=_usual_signature(signatures),
                )
            )
        differing_before = differing
    return starts


def _differing_parts[SignatureT: (TimeSignature, KeySignature)](
    signatures: Sequence[SignatureT | None],
) -> set[tuple[int, SignatureT]]:
    """The parts whose signature is not the usual one, each by its index."""
    if all(signature is None for signature in signatures):
        return set()
    usual_signature = _usual_signature(signatures)
    differing: set[tuple[int, SignatureT]] = set()
    for part_index, signature in enumerate(signatures):
        if signature is not None and signature != usual_signature:
            differing.add((part_index, signature))
    return differing


def _usual_signature[SignatureT: (TimeSignature, KeySignature)](
    signatures: Sequence[SignatureT | None],
) -> SignatureT:
    """What most parts have in force. At least one part must have a signature."""
    present = [signature for signature in signatures if signature is not None]
    return Counter(present).most_common(1)[0][0]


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

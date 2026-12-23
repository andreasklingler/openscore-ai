"""Correct a key signature that was read wrong at the start of a page.

Handwritten scores repeat the key on every page, so a key that changes exactly at a page start
is doubtful. It is corrected only with a witness: a transposing instrument whose written key at
the same place is unchanged. The correction is worked out from the stored score on every review
and export, so the user can undo it with a decision. Pure domain code.
"""

from collections.abc import Iterator
from dataclasses import dataclass, replace

from app.domain.review.corrected_score import AutomaticCorrections
from app.domain.review.edits import SetPrintedKeySignature
from app.domain.review.issue_id import IssueId, issue_id_for_score
from app.domain.review.issues import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.review.rule_checks.check_context import part_views_of
from app.domain.review.rule_checks.descriptions import describe_key_signature
from app.domain.review.rule_checks.page_break_signatures import PageBreak, page_breaks_of_part
from app.domain.score.events import Chord, Event, Note, Rest
from app.domain.score.measure import Measure, Voice
from app.domain.score.pitch import Step
from app.domain.score.score import Part, Score
from app.domain.score.score_position import MEASURE_START, ScorePosition
from app.domain.score.signatures import KeySignature

PAGE_KEY_SLIP_CHECK_NAME = "page_key_slip"

_STEPS_IN_ORDER_OF_SHARPS = (Step.F, Step.C, Step.G, Step.D, Step.A, Step.E, Step.B)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Slip:
    """A page where some parts were read in a new key though the key did not change.

    Attributes:
        page_number: The page.
        wrong_key: The key read there.
        right_key: The key in force before the page.
        page_breaks: The first measure of the page, by the id of each part read wrong.
    """

    page_number: int
    wrong_key: KeySignature
    right_key: KeySignature
    page_breaks: dict[str, PageBreak]


@dataclass(frozen=True, slots=True, kw_only=True)
class _KeyChange:
    """The alteration a step was read with, and the one it has."""

    wrong_alterations: dict[Step, int]
    right_alterations: dict[Step, int]


def correct_page_key_slips(
    *, score: Score, undone_issue_ids: frozenset[IssueId]
) -> AutomaticCorrections:
    """Restore the key in force on every page that was read in a wrong one.

    Notes whose alteration came from the wrong key get the one of the right key.

    Args:
        score: A stored score version. It is not modified.
        undone_issue_ids: The corrections the user has undone, which are left out.
    """
    corrected_score = score
    issues: list[ReviewIssue] = []
    for slip in _slips(score):
        issue_id = issue_id_for_score(
            check_name=PAGE_KEY_SLIP_CHECK_NAME, finding_key=f"page{slip.page_number}"
        )
        if issue_id in undone_issue_ids:
            continue
        fixed_parts = tuple(_corrected_part(part=part, slip=slip) for part in corrected_score.parts)
        changed_note_count = sum(
            _count_changed_notes(before=before, after=after)
            for before, after in zip(corrected_score.parts, fixed_parts, strict=True)
        )
        corrected_score = replace(corrected_score, parts=fixed_parts)
        issues.append(_slip_issue(slip=slip, issue_id=issue_id, note_count=changed_note_count))
    return AutomaticCorrections(score=corrected_score, issues=tuple(issues))


def _slips(score: Score) -> Iterator[_Slip]:
    breaks_by_page: dict[int, list[tuple[Part, PageBreak]]] = {}
    for part in score.parts:
        for page_break in page_breaks_of_part(part_views_of(part)):
            page_number = page_break.first_measure.provenance.page_number
            breaks_by_page.setdefault(page_number, []).append((part, page_break))
    for page_number, part_breaks in sorted(breaks_by_page.items()):
        slip = _slip_of_page(page_number=page_number, part_breaks=part_breaks)
        if slip is not None:
            yield slip


def _slip_of_page(*, page_number: int, part_breaks: list[tuple[Part, PageBreak]]) -> _Slip | None:
    changed: dict[str, PageBreak] = {}
    key_pairs: set[tuple[KeySignature, KeySignature]] = set()
    has_witness = False
    for part, page_break in part_breaks:
        printed_key = page_break.first_measure.printed_key_signature
        key_before = page_break.signatures_before.key_signature
        if printed_key is None or key_before is None:
            continue
        is_transposing = part.transposition is not None
        if printed_key == key_before:
            has_witness = has_witness or is_transposing
        elif not is_transposing:
            changed[part.element_id] = page_break
            key_pairs.add((printed_key, key_before))
    if not has_witness or len(key_pairs) != 1:
        return None
    ((wrong_key, right_key),) = key_pairs
    return _Slip(
        page_number=page_number, wrong_key=wrong_key, right_key=right_key, page_breaks=changed
    )


def _alterations(key: KeySignature) -> dict[Step, int]:
    """The alteration each step has in a key."""
    alterations = dict.fromkeys(Step, 0)
    steps = _STEPS_IN_ORDER_OF_SHARPS if key.fifths > 0 else _STEPS_IN_ORDER_OF_SHARPS[::-1]
    for step in steps[: abs(key.fifths)]:
        alterations[step] = 1 if key.fifths > 0 else -1
    return alterations


def _corrected_part(*, part: Part, slip: _Slip) -> Part:
    """Remove the wrong key and correct the notes up to the next printed key."""
    page_break = slip.page_breaks.get(part.element_id)
    if page_break is None:
        return part
    key_change = _KeyChange(
        wrong_alterations=_alterations(slip.wrong_key),
        right_alterations=_alterations(slip.right_key),
    )
    first_index = page_break.first_measure.index
    measures = list(part.measures)
    for index in range(first_index, len(measures)):
        measure = measures[index]
        if index > first_index and measure.printed_key_signature not in (None, slip.wrong_key):
            break
        measures[index] = _corrected_measure(measure=measure, key_change=key_change)
    return replace(part, measures=tuple(measures))


def _corrected_measure(*, measure: Measure, key_change: _KeyChange) -> Measure:
    voices = tuple(_corrected_voice(voice=voice, key_change=key_change) for voice in measure.voices)
    return replace(measure, voices=voices, printed_key_signature=None)


def _corrected_voice(*, voice: Voice, key_change: _KeyChange) -> Voice:
    events = tuple(_corrected_event(event=event, key_change=key_change) for event in voice.events)
    return replace(voice, events=events)


def _corrected_event(*, event: Event, key_change: _KeyChange) -> Event:
    match event:
        case Note():
            return _corrected_note(note=event, key_change=key_change)
        case Chord():
            notes = tuple(_corrected_note(note=note, key_change=key_change) for note in event.notes)
            return Chord(notes=notes)
        case Rest():
            return event


def _corrected_note(*, note: Note, key_change: _KeyChange) -> Note:
    step = note.pitch.step
    if note.pitch.alteration != key_change.wrong_alterations[step]:
        return note
    alteration = key_change.right_alterations[step]
    return replace(note, pitch=replace(note.pitch, alteration=alteration))


def _count_changed_notes(*, before: Part, after: Part) -> int:
    return sum(
        old_event != new_event
        for old_measure, new_measure in zip(before.measures, after.measures, strict=True)
        for old_voice, new_voice in zip(old_measure.voices, new_measure.voices, strict=True)
        for old_event, new_event in zip(old_voice.events, new_voice.events, strict=True)
    )


def _slip_issue(*, slip: _Slip, issue_id: IssueId, note_count: int) -> ReviewIssue:
    first_break = next(iter(slip.page_breaks.values()))
    first_measure = first_break.first_measure
    undo = SetPrintedKeySignature(element_id=first_measure.element_id, key_signature=slip.wrong_key)
    notes = "1 note" if note_count == 1 else f"{note_count} notes"
    message = (
        f"Page {slip.page_number} was read with a key signature of "
        f"{describe_key_signature(slip.wrong_key)}, but the transposing instruments show no key "
        f"change. It is {describe_key_signature(slip.right_key)} as before, and {notes} changed "
        "with it."
    )
    return ReviewIssue(
        issue_id=issue_id,
        check_name=PAGE_KEY_SLIP_CHECK_NAME,
        level=IssueLevel.SCORE,
        page_number=slip.page_number,
        position=ScorePosition(measure_index=first_measure.index, offset=MEASURE_START),
        message=message,
        suggested_action=SuggestedFix(
            description=f"Undo: keep {describe_key_signature(slip.wrong_key)}", edits=(undo,)
        ),
        is_pre_corrected=True,
    )

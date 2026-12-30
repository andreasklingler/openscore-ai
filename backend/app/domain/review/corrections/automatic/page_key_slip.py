"""Correct a key signature that was read wrong at the start of a page.

Handwritten scores repeat the key on every page, so a key that changes exactly at a page start
is doubtful. It is corrected only with a witness: a transposing instrument whose written key at
the same place is unchanged. The correction is worked out from the stored score on every review
and export, so the user can undo it with a decision. Pure domain code.
"""

from collections.abc import Iterator
from dataclasses import dataclass, replace
from itertools import chain

from app.domain.review.corrections.automatic.missing_pages import page_gaps, page_numbers_of
from app.domain.review.model.edits.bar_edit_types import SetPrintedKeySignature, SetVoice
from app.domain.review.model.edits.note_edit_types import AddChordNote, InsertEvent, ReplaceEvent
from app.domain.review.model.issues.issue_id import IssueId, issue_id_for_score
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.review.model.records.corrected_score import AutomaticCorrections
from app.domain.review.model.records.recorded_decisions import RecordedDecision, accepted_issue_ids
from app.domain.review.rule_checks.basics.check_context import part_views_of
from app.domain.review.rule_checks.basics.descriptions import describe_key_signature
from app.domain.review.rule_checks.structure.page_break_signatures import (
    PageBreak,
    page_breaks_of_part,
)
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.basics.score_position import MEASURE_START, ScorePosition
from app.domain.score.basics.signatures import KeySignature
from app.domain.score.model.events import (
    Chord,
    Event,
    Note,
    Rest,
    notes_and_rests_of_event,
    notes_of_event,
)
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part, Score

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
    """How the notes of a slip are corrected.

    Attributes:
        wrong_alterations: The alteration each step has in the key that was read.
        right_alterations: The alteration each step has in the key in force.
        confirmed_ids: The notes to leave alone.
        end_index: The first measure the slip no longer reaches, or None for the score's end.
    """

    wrong_alterations: dict[Step, int]
    right_alterations: dict[Step, int]
    confirmed_ids: frozenset[ElementId]
    end_index: int | None


def correct_page_key_slips(
    *, score: Score, decisions: tuple[RecordedDecision, ...]
) -> AutomaticCorrections:
    """Restore the key in force on every page that was read in a wrong one.

    Notes whose alteration came from the wrong key get the one of the right key, also an
    accidental that happens to match it. Notes the user put there by accepting a fix stay.
    Pages are taken in order, each against the key in force after the corrections before it.

    Args:
        score: A stored score version. It is not modified.
        decisions: The job's decisions; an accepted correction issue undoes the correction.
    """
    undone_issue_ids = accepted_issue_ids(decisions)
    confirmed_ids = confirmed_element_ids(decisions)
    corrected_score = score
    issues: list[ReviewIssue] = []
    for page_number in _later_page_numbers(score):
        slip = _slip_of_page(score=corrected_score, page_number=page_number)
        issue_id = issue_id_for_score(
            check_name=PAGE_KEY_SLIP_CHECK_NAME, finding_key=f"page{page_number}"
        )
        is_undone = issue_id in undone_issue_ids
        if slip is not None and not is_undone:
            before = corrected_score
            corrected_score = _score_without_slip(
                score=before, slip=slip, confirmed_ids=confirmed_ids
            )
            note_count = _count_changed_notes(before=before, after=corrected_score)
            issues.append(_slip_issue(slip=slip, issue_id=issue_id, note_count=note_count))
    return AutomaticCorrections(score=corrected_score, issues=tuple(issues))


def _score_without_slip(*, score: Score, slip: _Slip, confirmed_ids: frozenset[ElementId]) -> Score:
    key_change = _KeyChange(
        wrong_alterations=_alterations(slip.wrong_key),
        right_alterations=_alterations(slip.right_key),
        confirmed_ids=confirmed_ids,
        end_index=_end_of_slip(score=score, slip=slip),
    )
    parts = tuple(
        _corrected_part(part=part, slip=slip, key_change=key_change) for part in score.parts
    )
    return replace(score, parts=parts)


def confirmed_element_ids(decisions: tuple[RecordedDecision, ...]) -> frozenset[ElementId]:
    """The notes and rests the user put into the score: by a fix, a correction or a put back."""
    confirmed_ids: set[ElementId] = set()
    for decision in decisions:
        for edit in decision.accepted_edits:
            if isinstance(edit, ReplaceEvent):
                confirmed_ids.add(edit.element_id)
            elif isinstance(edit, InsertEvent):
                confirmed_ids.add(edit.event_id)
            elif isinstance(edit, AddChordNote):
                confirmed_ids.add(edit.note_id)
            elif isinstance(edit, SetVoice):
                confirmed_ids.update(_element_ids(edit.voice))
    return frozenset(confirmed_ids)


def _element_ids(voice: Voice) -> list[ElementId]:
    elements = chain.from_iterable(map(notes_and_rests_of_event, voice.events))
    return [element.element_id for element in elements]


def _later_page_numbers(score: Score) -> list[int]:
    """Every page of the score but its first."""
    page_numbers = {
        measure.provenance.page_number for part in score.parts for measure in part.measures
    }
    return sorted(page_numbers)[1:]


@dataclass(frozen=True, slots=True, kw_only=True)
class _KeyPair:
    """The key printed at a page start and the key in force before it."""

    read_key: KeySignature
    key_in_force: KeySignature

    @property
    def is_changed(self) -> bool:
        return self.read_key != self.key_in_force


@dataclass(frozen=True, slots=True, kw_only=True)
class _PageStart:
    """How one part starts a page."""

    part: Part
    page_break: PageBreak

    @property
    def is_transposing(self) -> bool:
        return self.part.transposition is not None

    @property
    def key_pair(self) -> _KeyPair | None:
        """None where no key is printed or none was in force."""
        read_key = self.page_break.first_measure.printed_key_signature
        key_in_force = self.page_break.signatures_before.key_signature
        if read_key is None or key_in_force is None:
            return None
        return _KeyPair(read_key=read_key, key_in_force=key_in_force)

    @property
    def is_key_changed(self) -> bool:
        return self.key_pair is not None and self.key_pair.is_changed

    @property
    def is_key_kept(self) -> bool:
        return self.key_pair is not None and not self.key_pair.is_changed

    def follows_a_gap(self, *, page_number: int) -> bool:
        # Pages of an added scan stand between others, so only a page found nowhere is a gap.
        return page_number - 1 not in page_numbers_of(self.part)


def _slip_of_page(*, score: Score, page_number: int) -> _Slip | None:
    """A page was read in a wrong key if only some non-transposing parts changed key there.

    A transposing part that kept its key is the witness. A transposing part that changed it
    shows a real change of key. The parts that changed must all have changed from one same key
    to one same other key. A page after a gap is left alone: the missing page may have changed
    the key.
    """
    page_starts = _page_starts(score=score, page_number=page_number)
    is_after_a_gap = any(start.follows_a_gap(page_number=page_number) for start in page_starts)
    if is_after_a_gap:
        return None
    is_real_key_change = any(start.is_transposing and start.is_key_changed for start in page_starts)
    if is_real_key_change:
        return None
    has_witness = any(start.is_transposing and start.is_key_kept for start in page_starts)
    changed = [start for start in page_starts if start.is_key_changed]
    key_pairs = {start.key_pair for start in changed if start.key_pair is not None}
    if has_witness and len(key_pairs) == 1:
        (key_pair,) = key_pairs
        return _Slip(
            page_number=page_number,
            wrong_key=key_pair.read_key,
            right_key=key_pair.key_in_force,
            page_breaks={start.part.element_id: start.page_break for start in changed},
        )
    return None


def _page_starts(*, score: Score, page_number: int) -> list[_PageStart]:
    return [
        _PageStart(part=part, page_break=page_break)
        for part in score.parts
        for page_break in page_breaks_of_part(part_views_of(part))
        if page_break.first_measure.provenance.page_number == page_number
    ]


def _alterations(key: KeySignature) -> dict[Step, int]:
    """The alteration each step has in a key."""
    alterations = dict.fromkeys(Step, 0)
    steps = _STEPS_IN_ORDER_OF_SHARPS if key.fifths > 0 else _STEPS_IN_ORDER_OF_SHARPS[::-1]
    for step in steps[: abs(key.fifths)]:
        alterations[step] = 1 if key.fifths > 0 else -1
    return alterations


def _end_of_slip(*, score: Score, slip: _Slip) -> int | None:
    """The first measure after the slip that may be in another key for real.

    That is where a transposing part prints a new key, or where a page is missing.
    """
    first_index = next(iter(slip.page_breaks.values())).first_measure.index
    ends = [
        index
        for part in score.parts
        for index in (*_key_changes(part), *page_gaps(part))
        if index > first_index
    ]
    return min(ends, default=None)


def _key_changes(part: Part) -> Iterator[int]:
    """Where a transposing part prints another key than the one it had."""
    if part.transposition is None:
        return
    key_in_force: KeySignature | None = None
    for measure in part.measures:
        printed_key = measure.printed_key_signature
        if printed_key is None:
            continue
        if key_in_force is not None and printed_key != key_in_force:
            yield measure.index
        key_in_force = printed_key


def _corrected_part(*, part: Part, slip: _Slip, key_change: _KeyChange) -> Part:
    """Remove the wrong key and correct the notes up to the next key that may be real."""
    page_break = slip.page_breaks.get(part.element_id)
    if page_break is None:
        return part
    first_index = page_break.first_measure.index
    measures = list(part.measures)
    for index in range(first_index, key_change.end_index or len(measures)):
        measure = measures[index]
        printed_key = measure.printed_key_signature
        prints_another_key = printed_key is not None and printed_key != slip.wrong_key
        if index > first_index and prints_another_key:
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
    """The note in the right key, and so the other readings the AI offered for it."""
    if note.element_id in key_change.confirmed_ids:
        return note
    alternatives = tuple(
        replace(
            alternative,
            reading=replace(
                alternative.reading,
                pitch=_corrected_pitch(pitch=alternative.reading.pitch, key_change=key_change),
            ),
        )
        if isinstance(alternative.reading, NoteReading)
        else alternative
        for alternative in note.provenance.alternative_readings
    )
    return replace(
        note,
        pitch=_corrected_pitch(pitch=note.pitch, key_change=key_change),
        provenance=replace(note.provenance, alternative_readings=alternatives),
    )


def _corrected_pitch(*, pitch: Pitch, key_change: _KeyChange) -> Pitch:
    """A pitch altered as the wrong key has it gets the alteration of the right key."""
    is_from_wrong_key = pitch.alteration == key_change.wrong_alterations[pitch.step]
    if is_from_wrong_key:
        return replace(pitch, alteration=key_change.right_alterations[pitch.step])
    return pitch


def _count_changed_notes(*, before: Score, after: Score) -> int:
    """How many notes and chords are written differently after a correction."""
    return sum(
        _written_pitches(old_event) != _written_pitches(new_event)
        for old_part, new_part in zip(before.parts, after.parts, strict=True)
        for old_measure, new_measure in zip(old_part.measures, new_part.measures, strict=True)
        for old_voice, new_voice in zip(old_measure.voices, new_measure.voices, strict=True)
        for old_event, new_event in zip(old_voice.events, new_voice.events, strict=True)
    )


def _written_pitches(event: Event) -> tuple[Pitch, ...]:
    return tuple(note.pitch for note in notes_of_event(event))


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

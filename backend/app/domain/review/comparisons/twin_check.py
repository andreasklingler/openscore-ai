"""Doubt the notes that differ from their twin passage by one step.

A note is doubted when more places speak against it than for it. A place is where a note was
read on the sheet, so one note copied into two parts speaks only once. When two places stand
against each other, both notes are doubted, because which one was misread is not known.
"""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field

from app.domain.review.comparisons.passages import NotePair, steps_between, twin_note_pairs
from app.domain.review.harmony.note_lines import sounding_notes
from app.domain.review.harmony.pitches import letter_position
from app.domain.review.harmony.single_notes import alteration_in_key
from app.domain.review.model.edits.note_edit_types import ReplaceEvent
from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.review.rule_checks.basics.descriptions import describe_pitch
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import ALLOWED_ALTERATIONS, ALLOWED_OCTAVES, Pitch, Step
from app.domain.score.basics.provenance import BoundingBox, NoteReading
from app.domain.score.model.events import Note
from app.domain.score.model.measure import notes_and_rests_of_measure
from app.domain.score.model.score import Part, Score
from app.domain.score.views.effective_signatures import effective_signatures

TWIN_PASSAGE_CHECK_NAME = "twin_passage"
TWIN_PASSAGE_FINDING_KEY = "pitch"

_STEPS = tuple(Step)

type _ReadPlace = tuple[int, BoundingBox]


@dataclass(frozen=True, slots=True, kw_only=True)
class _WrittenNote:
    """A note as the score has it, with the key written where it stands."""

    note: Note
    key_fifths: int

    def read_place(self) -> _ReadPlace:
        return self.note.provenance.page_number, self.note.provenance.bounding_box


@dataclass(frozen=True, slots=True, kw_only=True)
class _Evidence:
    """What the twins of one note say about it."""

    places_that_agree: set[_ReadPlace] = field(default_factory=set[_ReadPlace])
    places_that_differ: dict[_ReadPlace, "_Difference"] = field(
        default_factory=dict[_ReadPlace, "_Difference"]
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _Difference:
    """What another place reads instead of the note."""

    steps: int
    """1 for the letter above the note's, -1 for the one below."""
    accidental: int
    """Semitones the twin adds to its own key, so that it carries across transposing parts."""


def find_twin_passage_issues(score: Score) -> tuple[ReviewIssue, ...]:
    """One issue for each note its twin passages speak against, offering their note.

    Args:
        score: The score to check.

    Returns:
        Element issues on the doubted notes.
    """
    written_notes = _written_notes(score)
    evidence = _evidence_by_note(score=score, written_notes=written_notes)
    issues: list[ReviewIssue] = []
    for element_id, of_note in evidence.items():
        is_outvoted = len(of_note.places_that_differ) > len(of_note.places_that_agree)
        is_single_against_single = (
            len(of_note.places_that_differ) == 1 and not of_note.places_that_agree
        )
        if is_outvoted or is_single_against_single:
            issues.extend(_issues_of_note(written=written_notes[element_id], evidence=of_note))
    return tuple(issues)


def _evidence_by_note(
    *, score: Score, written_notes: dict[ElementId, _WrittenNote]
) -> dict[ElementId, _Evidence]:
    evidence: defaultdict[ElementId, _Evidence] = defaultdict(_Evidence)
    for note, twin in _both_ways_around(twin_note_pairs(sounding_notes(score))):
        written_twin = written_notes[twin.element_id]
        twin_place = written_twin.read_place()
        if twin_place == written_notes[note.element_id].read_place():
            continue
        steps = steps_between(first=note, second=twin)
        _record(evidence=evidence[note.element_id], steps=steps, written_twin=written_twin)
    return dict(evidence)


def _both_ways_around(pairs: Iterator[NotePair]) -> Iterator[NotePair]:
    """Each note of a pair speaks about the other."""
    for first, second in pairs:
        yield first, second
        yield second, first


def _record(*, evidence: _Evidence, steps: int, written_twin: _WrittenNote) -> None:
    """Take down what one twin says: `steps` from the note to it, 0 for the same."""
    place = written_twin.read_place()
    if steps == 0:
        evidence.places_that_agree.add(place)
        return
    twin_pitch = written_twin.note.pitch
    in_key = alteration_in_key(step=twin_pitch.step, fifths=written_twin.key_fifths)
    accidental = twin_pitch.alteration - in_key
    evidence.places_that_differ[place] = _Difference(steps=steps, accidental=accidental)


def _issues_of_note(*, written: _WrittenNote, evidence: _Evidence) -> Iterator[ReviewIssue]:
    """The issue, unless the twins disagree on which way the note is off."""
    differences = list(evidence.places_that_differ.values())
    balance = sum(difference.steps for difference in differences)
    if balance == 0:
        return
    direction = 1 if balance > 0 else -1
    twin_reading = next(found for found in differences if found.steps == direction)
    offered = _offered_pitch(written=written, difference=twin_reading)
    if offered is None:
        return
    note = written.note
    name = describe_pitch(offered)
    replacement = NoteReading(pitch=offered, duration=note.duration, tied_to_next=note.tied_to_next)
    fix = SuggestedFix(
        description=f"Change to {name}",
        edits=(ReplaceEvent(element_id=note.element_id, replacement=replacement),),
    )
    yield ReviewIssue(
        issue_id=issue_id_for_element(
            check_name=TWIN_PASSAGE_CHECK_NAME,
            target_id=note.element_id,
            finding_key=TWIN_PASSAGE_FINDING_KEY,
        ),
        check_name=TWIN_PASSAGE_CHECK_NAME,
        level=IssueLevel.ELEMENT,
        target_id=note.element_id,
        page_number=note.provenance.page_number,
        message=(
            f"Another voice or a repeat of this passage suggests {name} here. "
            "One of them may be read one step off."
        ),
        suggested_action=fix,
    )


def _offered_pitch(*, written: _WrittenNote, difference: _Difference) -> Pitch | None:
    """The written note a step up or down, with the twin's accidental."""
    position = letter_position(written.note.pitch) + difference.steps
    octave, step_index = divmod(position, len(_STEPS))
    if octave not in ALLOWED_OCTAVES:
        return None
    step = _STEPS[step_index]
    alteration = alteration_in_key(step=step, fifths=written.key_fifths) + difference.accidental
    if alteration not in ALLOWED_ALTERATIONS:
        return None
    return Pitch(step=step, alteration=alteration, octave=octave)


def _written_notes(score: Score) -> dict[ElementId, _WrittenNote]:
    written_notes: dict[ElementId, _WrittenNote] = {}
    for part in score.parts:
        written_notes.update(_written_notes_of_part(part))
    return written_notes


def _written_notes_of_part(part: Part) -> Iterator[tuple[ElementId, _WrittenNote]]:
    for measure, signatures in zip(part.measures, effective_signatures(part), strict=True):
        key_signature = signatures.key_signature
        key_fifths = 0 if key_signature is None else key_signature.fifths
        for element in notes_and_rests_of_measure(measure):
            if isinstance(element, Note):
                yield element.element_id, _WrittenNote(note=element, key_fifths=key_fifths)

"""Drop doubts about a pitch that other parts play or sing at the same moment.

The parts of a piece double each other often: an organ plays what the choir sings. Where the
pitch of a doubtful note sounds in two other places at once, read on their own, the doubt is
most likely a false alarm. Pure domain code.
"""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, replace
from fractions import Fraction
from itertools import chain

from app.domain.review.model.edits import ReplaceEvent, ScoreEdit
from app.domain.review.model.issue_id import IssueId
from app.domain.review.model.issues import IssueLevel, ReviewIssue
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch, semitones_above_c0
from app.domain.score.basics.provenance import BoundingBox, NoteReading
from app.domain.score.instruments.instrument_transposition import INSTRUMENTS_THAT_TRANSPOSE_BY_KEY
from app.domain.score.model.events import Note, notes_and_rests_of_event
from app.domain.score.model.score import Part, Score
from app.domain.score.views.timed_events import TimedEvent, timed_events

PITCH_DOUBT_CHECK_NAMES = frozenset({"low_confidence", "note_head_position"})
"""The checks that only say a note was hard to read, not that it breaks a rule."""

CONFIRMING_PLACES_NEEDED = 2

CONFIRMED_PREFIX = "Not asked, because other parts have the same pitch. "

_PITCH_CLASSES = 12


@dataclass(frozen=True, slots=True, kw_only=True)
class _ReadPlace:
    """Where on the sheet a note was read; a unison copied into two parts is one place."""

    page_number: int
    bounding_box: BoundingBox


@dataclass(frozen=True, slots=True, kw_only=True)
class _SoundingNote:
    """A note with the time it sounds, the pitch class it sounds and where it was read."""

    part_id: ElementId
    note: Note
    measure_index: int
    start: Fraction
    end: Fraction
    transposition_semitones: int
    place: _ReadPlace

    def pitch_class(self, pitch: Pitch) -> int:
        """The pitch class a written pitch sounds as on this note's part."""
        return (semitones_above_c0(pitch) + self.transposition_semitones) % _PITCH_CLASSES


@dataclass(frozen=True, slots=True, kw_only=True)
class _SoundingNotes:
    """Every pitched note of a score, to ask what else sounds with one of them."""

    by_id: dict[ElementId, _SoundingNote]
    by_measure: dict[int, list[_SoundingNote]]

    def confirming_places(self, *, sounding: _SoundingNote, pitch: Pitch) -> int:
        """In how many other places the pitch is read for the moment the note starts."""
        wanted = sounding.pitch_class(pitch)
        places: set[_ReadPlace] = set()
        for other in self.by_measure[sounding.measure_index]:
            is_independent = _sounds_independently_at_start(other=other, sounding=sounding)
            is_same_pitch = other.pitch_class(other.note.pitch) == wanted
            if is_independent and is_same_pitch:
                places.add(other.place)
        return len(places)


def _sounds_independently_at_start(*, other: _SoundingNote, sounding: _SoundingNote) -> bool:
    """Whether the other note, of another part and read elsewhere, sounds as this one starts."""
    is_read_on_its_own = other.part_id != sounding.part_id and other.place != sounding.place
    return is_read_on_its_own and other.start <= sounding.start < other.end


def without_confirmed_doubts(
    *, issues: tuple[ReviewIssue, ...], score: Score
) -> tuple[ReviewIssue, ...]:
    """A doubt about a pitch is dropped when other parts confirm the pitch.

    A doubt stays if one of its fixes changes more than the pitch (the other parts say nothing
    about a note value), or offers a pitch that sounds in more places than the one read.

    Args:
        issues: The issues found on the score.
        score: The score they were found on.

    Returns:
        The issues that are left, in their order.
    """
    sounding_notes = _sounding_notes(score)
    return tuple(
        issue for issue in issues if _remains_doubtful(issue=issue, sounding_notes=sounding_notes)
    )


def confirmed_doubts_as_settled(
    *,
    issues: tuple[ReviewIssue, ...],
    kept_issues: tuple[ReviewIssue, ...],
    answered_issue_ids: frozenset[IssueId],
) -> tuple[ReviewIssue, ...]:
    """The doubts that were dropped, closed but still listed, so none disappears unseen.

    Args:
        issues: The issues found on the score.
        kept_issues: What `without_confirmed_doubts` left of them.
        answered_issue_ids: Doubts the AI's change dealt with, or the user took back; the
            entry of that change stands for them.

    Returns:
        The other issues, settled, in their order.
    """
    listed_ids = {issue.issue_id for issue in kept_issues} | answered_issue_ids
    return tuple(
        replace(issue, is_settled=True, message=f"{CONFIRMED_PREFIX}{issue.message}")
        for issue in issues
        if issue.issue_id not in listed_ids
    )


def _remains_doubtful(*, issue: ReviewIssue, sounding_notes: _SoundingNotes) -> bool:
    """Only a pitch doubt can be settled: by enough other places that speak for the pitch."""
    sounding = _doubted_note(issue=issue, sounding_notes=sounding_notes)
    if sounding is None:
        return True
    places = sounding_notes.confirming_places(sounding=sounding, pitch=sounding.note.pitch)
    is_heard_enough = places >= CONFIRMING_PLACES_NEEDED
    keeps_note_in_every_fix = all(
        _keeps_note_as_read(edit=edit, sounding=sounding, sounding_notes=sounding_notes)
        for fix in issue.offered_fixes()
        for edit in fix.edits
    )
    is_confirmed = is_heard_enough and keeps_note_in_every_fix
    return not is_confirmed


def _doubted_note(*, issue: ReviewIssue, sounding_notes: _SoundingNotes) -> _SoundingNote | None:
    """The note an issue says was hard to read, if that is all the issue says."""
    is_pitch_doubt = issue.check_name in PITCH_DOUBT_CHECK_NAMES
    is_about_one_note = issue.level is IssueLevel.ELEMENT
    if is_pitch_doubt and is_about_one_note and issue.target_id is not None:
        return sounding_notes.by_id.get(issue.target_id)
    return None


def _keeps_note_as_read(
    *, edit: ScoreEdit, sounding: _SoundingNote, sounding_notes: _SoundingNotes
) -> bool:
    """The other parts can only answer a change that offers another pitch for the same note."""
    if isinstance(edit, ReplaceEvent) and isinstance(edit.replacement, NoteReading):
        return _is_outweighed(
            offered=edit.replacement, sounding=sounding, sounding_notes=sounding_notes
        )
    return False


def _is_outweighed(
    *, offered: NoteReading, sounding: _SoundingNote, sounding_notes: _SoundingNotes
) -> bool:
    """The note as read wins unless the offered pitch is heard in more places. A tie keeps it.

    The other parts say nothing about a note value or about the octave.
    """
    read_pitch = sounding.note.pitch
    has_same_value = offered.duration == sounding.note.duration
    is_other_octave = offered.pitch != read_pitch and sounding.pitch_class(
        offered.pitch
    ) == sounding.pitch_class(read_pitch)
    if is_other_octave:
        return False
    places_as_read = sounding_notes.confirming_places(sounding=sounding, pitch=read_pitch)
    places_offered = sounding_notes.confirming_places(sounding=sounding, pitch=offered.pitch)
    return has_same_value and places_offered <= places_as_read


def _sounding_notes(score: Score) -> _SoundingNotes:
    by_id: dict[ElementId, _SoundingNote] = {}
    by_measure: defaultdict[int, list[_SoundingNote]] = defaultdict(list)
    known_parts = [part for part in score.parts if _has_known_sound(part)]
    for part in known_parts:
        for sounding in _sounding_notes_of_part(part):
            by_id[sounding.note.element_id] = sounding
            by_measure[sounding.measure_index].append(sounding)
    return _SoundingNotes(by_id=by_id, by_measure=dict(by_measure))


def _has_known_sound(part: Part) -> bool:
    """An instrument that transposes by key sounds unknown until the sheet names the key."""
    needs_key = part.instrument in INSTRUMENTS_THAT_TRANSPOSE_BY_KEY
    is_sound_unknown = needs_key and part.transposition is None
    return not is_sound_unknown


def _sounding_notes_of_part(part: Part) -> Iterator[_SoundingNote]:
    for voice_line in timed_events(part):
        events = chain.from_iterable(voice.events for voice in voice_line.measures)
        for timed_event in events:
            yield from _notes_of(part=part, timed_event=timed_event)


def _notes_of(*, part: Part, timed_event: TimedEvent) -> list[_SoundingNote]:
    semitones = 0 if part.transposition is None else part.transposition.semitones
    return [
        _SoundingNote(
            part_id=part.element_id,
            note=element,
            measure_index=timed_event.position.measure_index,
            start=timed_event.position.offset,
            end=timed_event.position.offset + timed_event.length,
            transposition_semitones=semitones,
            place=_ReadPlace(
                page_number=element.provenance.page_number,
                bounding_box=element.provenance.bounding_box,
            ),
        )
        for element in notes_and_rests_of_event(timed_event.event)
        if isinstance(element, Note)
    ]

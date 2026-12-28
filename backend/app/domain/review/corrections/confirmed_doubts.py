"""Drop doubts about a pitch that other parts play or sing at the same moment.

The parts of a piece double each other often: an organ plays what the choir sings. Where the
pitch of a doubtful note sounds in two other places at once, read on their own, the doubt is
most likely a false alarm. Pure domain code.
"""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction
from itertools import chain

from app.domain.review.model.edits import ReplaceEvent, ScoreEdit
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
        places = {
            other.place
            for other in self.by_measure[sounding.measure_index]
            if _sounds_independently_at_start(other=other, sounding=sounding)
            and other.pitch_class(other.note.pitch) == wanted
        }
        return len(places)


def _sounds_independently_at_start(*, other: _SoundingNote, sounding: _SoundingNote) -> bool:
    """Whether the other note, of another part and read elsewhere, sounds as this one starts."""
    is_read_on_its_own = other.part_id != sounding.part_id and other.place != sounding.place
    return is_read_on_its_own and other.start <= sounding.start < other.end


def without_confirmed_doubts(
    *, issues: tuple[ReviewIssue, ...], score: Score
) -> tuple[ReviewIssue, ...]:
    """Leave out the doubts about notes whose pitch other parts confirm.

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
        issue for issue in issues if not _is_confirmed(issue=issue, sounding_notes=sounding_notes)
    )


def _is_confirmed(*, issue: ReviewIssue, sounding_notes: _SoundingNotes) -> bool:
    """Whether the issue is a pitch doubt the other parts speak against."""
    sounding = _doubted_note(issue=issue, sounding_notes=sounding_notes)
    if sounding is None:
        return False
    places = sounding_notes.confirming_places(sounding=sounding, pitch=sounding.note.pitch)
    if places < CONFIRMING_PLACES_NEEDED:
        return False
    return all(
        _is_outweighed(edit=edit, sounding=sounding, sounding_notes=sounding_notes)
        for fix in issue.offered_fixes()
        for edit in fix.edits
    )


def _doubted_note(*, issue: ReviewIssue, sounding_notes: _SoundingNotes) -> _SoundingNote | None:
    """The note an issue says was hard to read, if that is all the issue says."""
    is_pitch_doubt = (
        issue.check_name in PITCH_DOUBT_CHECK_NAMES and issue.level is IssueLevel.ELEMENT
    )
    if not is_pitch_doubt or issue.target_id is None:
        return None
    return sounding_notes.by_id.get(issue.target_id)


def _is_outweighed(
    *, edit: ScoreEdit, sounding: _SoundingNote, sounding_notes: _SoundingNotes
) -> bool:
    """Whether the other parts speak for the note as read rather than for this change.

    They can only speak about which pitch sounds: not about a note value, and not about the
    octave. A tie keeps the note as read.
    """
    if not isinstance(edit, ReplaceEvent) or not isinstance(edit.replacement, NoteReading):
        return False
    offered = edit.replacement
    if offered.duration != sounding.note.duration:
        return False
    is_same_pitch_class = sounding.pitch_class(offered.pitch) == sounding.pitch_class(
        sounding.note.pitch
    )
    is_other_octave = offered.pitch != sounding.note.pitch and is_same_pitch_class
    if is_other_octave:
        return False
    places_as_read = sounding_notes.confirming_places(sounding=sounding, pitch=sounding.note.pitch)
    places_offered = sounding_notes.confirming_places(sounding=sounding, pitch=offered.pitch)
    return places_offered <= places_as_read


def _sounding_notes(score: Score) -> _SoundingNotes:
    by_id: dict[ElementId, _SoundingNote] = {}
    by_measure: defaultdict[int, list[_SoundingNote]] = defaultdict(list)
    for part in score.parts:
        is_sound_unknown = (
            part.transposition is None and part.instrument in INSTRUMENTS_THAT_TRANSPOSE_BY_KEY
        )
        if is_sound_unknown:
            continue
        for sounding in _sounding_notes_of_part(part):
            by_id[sounding.note.element_id] = sounding
            by_measure[sounding.measure_index].append(sounding)
    return _SoundingNotes(by_id=by_id, by_measure=dict(by_measure))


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

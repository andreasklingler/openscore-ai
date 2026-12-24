"""Drop doubts about a pitch that other parts play or sing at the same moment.

The parts of a piece double each other often: an organ plays what the choir sings. Where the
pitch of a doubtful note sounds in two other places at once, read on their own, the doubt is
most likely a false alarm. Pure domain code.
"""

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction

from app.domain.review.model.edits import (
    ReplaceEvent,
)
from app.domain.review.model.issues import (
    IssueLevel,
    ReviewIssue,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.pitch import (
    Pitch,
    semitones_above_c0,
)
from app.domain.score.basics.provenance import (
    BoundingBox,
    NoteReading,
)
from app.domain.score.instruments.instrument_transposition import (
    INSTRUMENTS_THAT_TRANSPOSE_BY_KEY,
)
from app.domain.score.model.events import (
    Note,
    notes_and_rests_of_event,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from app.domain.score.views.timed_events import (
    TimedEvent,
    timed_events,
)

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
            if other.part_id != sounding.part_id
            and other.place != sounding.place
            and other.start <= sounding.start < other.end
            and other.pitch_class(other.note.pitch) == wanted
        }
        return len(places)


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
    if issue.check_name not in PITCH_DOUBT_CHECK_NAMES or issue.level is not IssueLevel.ELEMENT:
        return False
    sounding = None if issue.target_id is None else sounding_notes.by_id.get(issue.target_id)
    if sounding is None:
        return False
    places = sounding_notes.confirming_places(sounding=sounding, pitch=sounding.note.pitch)
    if places < CONFIRMING_PLACES_NEEDED:
        return False
    for fix in issue.offered_fixes():
        for edit in fix.edits:
            if not isinstance(edit, ReplaceEvent) or not isinstance(edit.replacement, NoteReading):
                return False
            if edit.replacement.duration != sounding.note.duration:
                return False
            replacement = edit.replacement.pitch
            is_other_octave = replacement != sounding.note.pitch and sounding.pitch_class(
                replacement
            ) == sounding.pitch_class(sounding.note.pitch)
            if is_other_octave:
                # The other parts say nothing about the octave.
                return False
            other_places = sounding_notes.confirming_places(
                sounding=sounding, pitch=edit.replacement.pitch
            )
            if other_places > places:
                return False
    return True


def _sounding_notes(score: Score) -> _SoundingNotes:
    by_id: dict[ElementId, _SoundingNote] = {}
    by_measure: defaultdict[int, list[_SoundingNote]] = defaultdict(list)
    for part in score.parts:
        is_sound_unknown = (
            part.transposition is None and part.instrument in INSTRUMENTS_THAT_TRANSPOSE_BY_KEY
        )
        if is_sound_unknown:
            continue
        for voice_line in timed_events(part):
            for voice_in_measure in voice_line.measures:
                for timed_event in voice_in_measure.events:
                    for sounding in _notes_of(part=part, timed_event=timed_event):
                        by_id[sounding.note.element_id] = sounding
                        by_measure[sounding.measure_index].append(sounding)
    return _SoundingNotes(by_id=by_id, by_measure=dict(by_measure))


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

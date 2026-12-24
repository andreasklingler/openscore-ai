"""Ways to make a voice fill its measure, ranked from the most to the least likely.

Four kinds of change are tried: an alternative reading the AI gave, another duration for one
note or rest, rests added at the end of a short voice, and notes and rests removed from a long
one. Every candidate is a whole fix: applying it makes the voice fill the measure.

Ranking: a rhythm that another voice of the same measure already has comes first, then the
AI's own alternative, then the change to the element the AI was least sure about, then the
smallest change.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import assert_never

from app.domain.review.model.edits import (
    AppendRest,
    RemoveEvent,
    RemoveTie,
    ReplaceEvent,
    ScoreEdit,
)
from app.domain.review.model.issues import (
    SuggestedFix,
)
from app.domain.review.rule_checks.basics.descriptions import (
    describe_duration,
    describe_reading,
)
from app.domain.review.rule_checks.rhythm.voice_fit import (
    EventFit,
    fit_of_reading,
    fit_of_timed_event,
    mismatch_of_event_fits,
    total_length,
)
from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.score.basics.element_id import (
    ElementId,
    element_id_from_text,
)
from app.domain.score.basics.provenance import (
    EventReading,
    NoteReading,
    RestReading,
)
from app.domain.score.model.events import (
    Chord,
    Note,
    Rest,
    alternatives_that_can_replace,
    notes_and_rests_of_event,
    notes_of_event,
)
from app.domain.score.views.timed_events import (
    TimedEvent,
)

MAXIMUM_OFFERED_FIXES = 3

_DOT_COUNTS_OFFERED = (0, 1)
_ALL_DURATIONS = tuple(
    Duration(note_value=note_value, dots=dots)
    for note_value in NoteValue
    for dots in _DOT_COUNTS_OFFERED
)
_REST_DURATIONS_LONGEST_FIRST = tuple(Duration(note_value=note_value) for note_value in NoteValue)
_CONFIDENCE_WHEN_NOTHING_IS_CHANGED = 1.0


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceToFix:
    """A voice that does not fill its measure.

    Attributes:
        measure_id: The measure.
        voice_number: The voice line.
        events: The voice's notes, rests and chords in time order.
        measure_length: The length the time signature in force asks for.
        reference_rhythms: The event lengths of the voices of the same measure, in any part,
            that do fill it.
    """

    measure_id: ElementId
    voice_number: int
    events: tuple[TimedEvent, ...]
    measure_length: Fraction
    reference_rhythms: frozenset[tuple[Fraction, ...]]


type _EventContent = tuple[EventReading, ...]
"""What one event holds: one reading per note of a chord, else one."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _Candidate:
    """A fix with what it is ranked by."""

    fix: SuggestedFix
    resulting_events: tuple[_EventContent, ...]
    """What the voice holds after the fix: fixes with equal results are one choice."""
    resulting_lengths: tuple[Fraction, ...]
    changed_position: int | None = None
    """The one event the fix changes or removes, counted from 1."""
    is_alternative_reading: bool = False
    changed_confidence: float
    change_size: Fraction

    def rank(
        self, reference_rhythms: frozenset[tuple[Fraction, ...]]
    ) -> tuple[bool, bool, float, Fraction]:
        """Lower ranks come first."""
        follows_another_voice = self.resulting_lengths in reference_rhythms
        return (
            not follows_another_voice,
            not self.is_alternative_reading,
            self.changed_confidence,
            self.change_size,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class _ReadingAt:
    """Another reading for one element of the voice."""

    event_position: int
    element: Note | Rest
    reading: EventReading


def fixes_from_alternative_readings(voice: VoiceToFix) -> tuple[SuggestedFix, ...]:
    """Every alternative reading of one note or rest that makes the voice fill the measure."""
    return tuple(candidate.fix for candidate in _alternative_reading_candidates(voice))


def ranked_fixes(voice: VoiceToFix) -> tuple[SuggestedFix, ...]:
    """Return the best ways to make the voice fill its measure, the most likely first.

    An empty voice gets none: nothing is known about what belongs there.
    """
    if len(voice.events) == 0:
        return ()
    candidates = [
        *_alternative_reading_candidates(voice),
        *_duration_change_candidates(voice),
        *_append_rest_candidates(voice),
        *_remove_one_rest_candidates(voice),
    ]
    if len(candidates) == 0:
        candidates = _cut_end_candidates(voice)
    candidates.sort(key=lambda candidate: candidate.rank(voice.reference_rhythms))
    distinct_candidates: dict[tuple[_EventContent, ...], _Candidate] = {}
    for candidate in candidates:
        distinct_candidates.setdefault(candidate.resulting_events, candidate)
    offered_candidates = list(distinct_candidates.values())[:MAXIMUM_OFFERED_FIXES]
    return _fixes_with_distinct_descriptions(offered_candidates)


def _fixes_with_distinct_descriptions(
    candidates: Sequence[_Candidate],
) -> tuple[SuggestedFix, ...]:
    """Where two fixes read the same, say which note or rest each one changes."""
    descriptions = [candidate.fix.description for candidate in candidates]
    fixes: list[SuggestedFix] = []
    for candidate in candidates:
        fix = candidate.fix
        is_ambiguous = descriptions.count(fix.description) > 1
        if is_ambiguous and candidate.changed_position is not None:
            description = f"{fix.description} at position {candidate.changed_position}"
            fix = replace(fix, description=description)
        fixes.append(fix)
    return tuple(fixes)


def _current_content(voice: VoiceToFix) -> list[_EventContent]:
    return [_content_of(timed_event) for timed_event in voice.events]


def _content_with_last_tie_removed(contents: Sequence[_EventContent]) -> list[_EventContent]:
    """The contents after `_ties_to_remove_at_end` has been applied to them."""
    if len(contents) == 0:
        return []
    untied_readings = tuple(
        replace(reading, tied_to_next=False) if isinstance(reading, NoteReading) else reading
        for reading in contents[-1]
    )
    return [*contents[:-1], untied_readings]


def _content_of(timed_event: TimedEvent) -> _EventContent:
    return tuple(_reading_of(element) for element in notes_and_rests_of_event(timed_event.event))


def _reading_of(element: Note | Rest) -> EventReading:
    match element:
        case Note():
            return NoteReading(
                pitch=element.pitch,
                duration=element.duration,
                tied_to_next=element.tied_to_next,
            )
        case Rest():
            return RestReading(duration=element.duration, is_full_measure=element.is_full_measure)
        case _:
            assert_never(element)


def _content_with_reading(*, timed_event: TimedEvent, reading_at: _ReadingAt) -> _EventContent:
    """The event after one of its elements is read differently; a chord shares its duration."""
    contents: list[EventReading] = []
    for element in notes_and_rests_of_event(timed_event.event):
        if element.element_id == reading_at.element.element_id:
            contents.append(reading_at.reading)
            continue
        content = _reading_of(element)
        if isinstance(reading_at.reading, NoteReading):
            content = replace(content, duration=reading_at.reading.duration)
        contents.append(content)
    return tuple(contents)


def _current_fits(voice: VoiceToFix) -> list[EventFit]:
    return [fit_of_timed_event(timed_event) for timed_event in voice.events]


def _fills_measure(*, fits: Sequence[EventFit], voice: VoiceToFix) -> bool:
    mismatch = mismatch_of_event_fits(event_fits=fits, measure_length=voice.measure_length)
    return mismatch is None


def _lengths(fits: Sequence[EventFit]) -> tuple[Fraction, ...]:
    return tuple(fit.length for fit in fits)


def _candidate_for_reading(
    *, voice: VoiceToFix, reading_at: _ReadingAt, description: str
) -> _Candidate | None:
    """The candidate that reads one element differently, if the voice then fills the measure."""
    fits = _current_fits(voice)
    old_length = fits[reading_at.event_position].length
    new_fit = fit_of_reading(reading=reading_at.reading, measure_length=voice.measure_length)
    fits[reading_at.event_position] = new_fit
    if not _fills_measure(fits=fits, voice=voice):
        return None
    edit = ReplaceEvent(element_id=reading_at.element.element_id, replacement=reading_at.reading)
    content = _current_content(voice)
    timed_event = voice.events[reading_at.event_position]
    content[reading_at.event_position] = _content_with_reading(
        timed_event=timed_event, reading_at=reading_at
    )
    return _Candidate(
        fix=SuggestedFix(description=description, edits=(edit,)),
        resulting_events=tuple(content),
        changed_position=reading_at.event_position + 1,
        resulting_lengths=_lengths(fits),
        changed_confidence=reading_at.element.provenance.confidence,
        change_size=abs(new_fit.length - old_length),
    )


def _alternative_reading_candidates(voice: VoiceToFix) -> list[_Candidate]:
    """Try every alternative reading of every note and rest in place of its event.

    A fix on any note of a chord gives all its notes the new duration, so readings of one chord
    that change nothing but the duration count once per duration.
    """
    candidates: list[_Candidate] = []
    chord_durations_seen: set[tuple[int, Duration]] = set()
    for event_position, timed_event in enumerate(voice.events):
        for element in notes_and_rests_of_event(timed_event.event):
            alternatives = alternatives_that_can_replace(element=element, event=timed_event.event)
            for alternative in alternatives:
                reading = alternative.reading
                candidate = _candidate_for_reading(
                    voice=voice,
                    reading_at=_ReadingAt(
                        event_position=event_position, element=element, reading=reading
                    ),
                    description=f"Change to {describe_reading(reading)}",
                )
                if candidate is None:
                    continue
                if _changes_only_chord_duration(
                    event=timed_event, element=element, reading=reading
                ):
                    chord_duration = (event_position, reading.duration)
                    if chord_duration in chord_durations_seen:
                        continue
                    chord_durations_seen.add(chord_duration)
                candidates.append(replace(candidate, is_alternative_reading=True))
    return candidates


def _changes_only_chord_duration(
    *, event: TimedEvent, element: Note | Rest, reading: EventReading
) -> bool:
    if not isinstance(event.event, Chord):
        return False
    if not isinstance(element, Note) or not isinstance(reading, NoteReading):
        return False
    return (reading.pitch, reading.tied_to_next) == (element.pitch, element.tied_to_next)


def _duration_change_candidates(voice: VoiceToFix) -> list[_Candidate]:
    """Give one note, chord or rest the duration that makes the voice fill the measure."""
    fits = _current_fits(voice)
    missing_length = voice.measure_length - total_length(fits)
    candidates: list[_Candidate] = []
    for event_position, timed_event in enumerate(voice.events):
        needed_length = fits[event_position].length + missing_length
        duration = _duration_of_length(needed_length)
        if duration is None:
            continue
        # A chord has one duration: changing its first note changes all of them.
        element = notes_and_rests_of_event(timed_event.event)[0]
        reading = _with_duration(element=element, duration=duration)
        if reading is None:
            continue
        candidate = _candidate_for_reading(
            voice=voice,
            reading_at=_ReadingAt(event_position=event_position, element=element, reading=reading),
            description=(
                f"Make the {_describe_element(element)} at position {event_position + 1} "
                f"{_with_article(describe_duration(duration))}"
            ),
        )
        if candidate is not None:
            candidates.append(candidate)
    return candidates


def _duration_of_length(length: Fraction) -> Duration | None:
    for duration in _ALL_DURATIONS:
        if duration.length() == length:
            return duration
    return None


def _with_duration(*, element: Note | Rest, duration: Duration) -> EventReading | None:
    """The element as read, with another duration.

    `None` for a full-measure rest, and for a change to a note or rest in a tuplet: the offered
    durations are plain ones, so they would take it out of its tuplet.
    """
    if element.duration.tuplet is not None and duration != element.duration:
        return None
    match element:
        case Note():
            return NoteReading(
                pitch=element.pitch, duration=duration, tied_to_next=element.tied_to_next
            )
        case Rest():
            if element.is_full_measure:
                return None
            return RestReading(duration=duration)
        case _:
            assert_never(element)


def _describe_element(element: Note | Rest) -> str:
    reading = _with_duration(element=element, duration=element.duration)
    if reading is None:
        return "full-measure rest"
    return describe_reading(reading)


def _append_rest_candidates(voice: VoiceToFix) -> list[_Candidate]:
    """Fill the end of a short voice with rests."""
    fits = _current_fits(voice)
    missing_length = voice.measure_length - total_length(fits)
    if missing_length <= 0:
        return []
    rest_durations = _rest_durations_filling(missing_length)
    edits: list[ScoreEdit] = [*_ties_to_remove_at_end(voice.events)]
    rest_ids = _unused_rest_ids(voice=voice, count=len(rest_durations))
    for rest_id, duration in zip(rest_ids, rest_durations, strict=True):
        edits.append(
            AppendRest(
                element_id=voice.measure_id,
                voice_number=voice.voice_number,
                rest_id=rest_id,
                duration=duration,
            )
        )
    new_fits = [*fits, *(EventFit(length=duration.length()) for duration in rest_durations)]
    if not _fills_measure(fits=new_fits, voice=voice):
        return []
    rest_words = " and ".join(_describe_new_rest(duration) for duration in rest_durations)
    added_events: list[_EventContent] = [
        (RestReading(duration=duration),) for duration in rest_durations
    ]
    return [
        _Candidate(
            fix=SuggestedFix(description=f"Add {rest_words} at the end", edits=tuple(edits)),
            resulting_events=(
                *_content_with_last_tie_removed(_current_content(voice)),
                *added_events,
            ),
            resulting_lengths=_lengths(new_fits),
            changed_confidence=_CONFIDENCE_WHEN_NOTHING_IS_CHANGED,
            change_size=missing_length,
        )
    ]


def _unused_rest_ids(*, voice: VoiceToFix, count: int) -> tuple[ElementId, ...]:
    """Ids for new rests; the voice may already hold rests an earlier fix added."""
    used_ids = {
        element.element_id
        for timed_event in voice.events
        for element in notes_and_rests_of_event(timed_event.event)
    }
    rest_ids: list[ElementId] = []
    rest_number = 1
    while len(rest_ids) < count:
        rest_id = element_id_from_text(f"{voice.measure_id}-v{voice.voice_number}-fix{rest_number}")
        if rest_id not in used_ids:
            rest_ids.append(rest_id)
        rest_number += 1
    return tuple(rest_ids)


def _describe_new_rest(duration: Duration) -> str:
    return f"{_with_article(describe_duration(duration))} rest"


def _with_article(words: str) -> str:
    article = "an" if words.startswith("eighth") else "a"
    return f"{article} {words}"


def _rest_durations_filling(length: Fraction) -> tuple[Duration, ...]:
    """Undotted rests, longest first, as far as they fit into `length`."""
    remaining_length = length
    durations: list[Duration] = []
    for duration in _REST_DURATIONS_LONGEST_FIRST:
        while duration.length() <= remaining_length:
            durations.append(duration)
            remaining_length -= duration.length()
    return tuple(durations)


def _ties_to_remove_at_end(events: Sequence[TimedEvent]) -> tuple[RemoveTie, ...]:
    """A tie on the last of these events would lead into whatever now follows it, so it goes."""
    if len(events) == 0:
        return ()
    return tuple(
        RemoveTie(element_id=note.element_id)
        for note in notes_of_event(events[-1].event)
        if note.tied_to_next
    )


def _remove_one_rest_candidates(voice: VoiceToFix) -> list[_Candidate]:
    """Drop one rest, if the voice then fills the measure.

    A tie into the rest goes too. A tie from the measure before into a first rest is not seen
    here; the tie check reports it if it then leads to a different pitch.
    """
    candidates: list[_Candidate] = []
    for event_position, timed_event in enumerate(voice.events):
        event = timed_event.event
        if not isinstance(event, Rest):
            continue
        fits = _current_fits(voice)
        removed_fit = fits.pop(event_position)
        if not _fills_measure(fits=fits, voice=voice):
            continue
        description = f"Remove the {_describe_element(event)} at position {event_position + 1}"
        edits: tuple[ScoreEdit, ...] = (
            *_ties_to_remove_at_end(voice.events[:event_position]),
            RemoveEvent(element_id=event.element_id),
        )
        content = _current_content(voice)
        content = [
            *_content_with_last_tie_removed(content[:event_position]),
            *content[event_position + 1 :],
        ]
        candidates.append(
            _Candidate(
                fix=SuggestedFix(description=description, edits=edits),
                resulting_events=tuple(content),
                changed_position=event_position + 1,
                resulting_lengths=_lengths(fits),
                changed_confidence=event.provenance.confidence,
                change_size=removed_fit.length,
            )
        )
    return candidates


def _events_to_cut(voice: VoiceToFix) -> int:
    """How many events must go from the end until the rest is no longer than the measure."""
    fits = _current_fits(voice)
    kept_count = len(fits)
    while kept_count > 1 and total_length(fits[:kept_count]) > voice.measure_length:
        kept_count -= 1
    return len(fits) - kept_count


def _cut_end_candidates(voice: VoiceToFix) -> list[_Candidate]:
    """For a long voice no single change can mend: remove from the end, then fill with rests."""
    cut_count = _events_to_cut(voice)
    if cut_count == 0:
        return []
    kept_events = voice.events[:-cut_count]
    removed_events = voice.events[-cut_count:]
    shorter_voice = replace(voice, events=kept_events)
    removals: list[ScoreEdit] = [
        RemoveEvent(element_id=notes_and_rests_of_event(timed_event.event)[0].element_id)
        for timed_event in removed_events
    ]
    description = _describe_cut(removed_events)
    changed_length = total_length([fit_of_timed_event(event) for event in removed_events])
    if _fills_measure(fits=_current_fits(shorter_voice), voice=voice):
        return [
            _Candidate(
                fix=SuggestedFix(
                    description=description,
                    edits=(*removals, *_ties_to_remove_at_end(kept_events)),
                ),
                resulting_events=tuple(
                    _content_with_last_tie_removed(_current_content(shorter_voice))
                ),
                resulting_lengths=_lengths(_current_fits(shorter_voice)),
                changed_confidence=_CONFIDENCE_WHEN_NOTHING_IS_CHANGED,
                change_size=changed_length,
            )
        ]
    # Rests can only be added if they fit the gap; otherwise there is no whole fix.
    return [
        replace(
            fill,
            fix=SuggestedFix(
                description=f"{description}, then {fill.fix.description.lower()}",
                edits=(*removals, *fill.fix.edits),
            ),
            change_size=changed_length,
        )
        for fill in _append_rest_candidates(shorter_voice)
    ]


def _describe_cut(removed_events: Sequence[TimedEvent]) -> str:
    """Count the notes of a removed chord one by one, so nothing disappears unannounced."""
    removed_count = sum(
        len(notes_and_rests_of_event(timed_event.event)) for timed_event in removed_events
    )
    if removed_count == 1:
        return "Remove the last note or rest"
    return f"Remove the last {removed_count} notes and rests"

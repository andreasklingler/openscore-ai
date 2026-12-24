"""Ways to make a voice fill its measure, ranked from the most to the least likely.

Four kinds of change are tried: an alternative reading the AI gave, another duration for one
note or rest, rests added at the end of a short voice, and notes and rests removed from a long
one. Every candidate is a whole fix: applying it makes the voice fill the measure.

Ranking: a rhythm that another voice of the same measure already has comes first, then the
AI's own alternative, then the change to the element the AI was least sure about, then the
smallest change.
"""

from collections.abc import Sequence
from dataclasses import replace
from fractions import Fraction

from app.domain.review.model.edits import ReplaceEvent
from app.domain.review.model.issues import SuggestedFix
from app.domain.review.rule_checks.basics.descriptions import describe_duration, describe_reading
from app.domain.review.rule_checks.rhythm.fix_candidates import (
    Candidate,
    ReadingAt,
    VoiceContent,
    VoiceToFix,
    current_content,
    current_fits,
    describe_element,
    fills_measure,
    lengths_of_fits,
    reading_of,
    with_article,
    with_duration,
)
from app.domain.review.rule_checks.rhythm.length_fixes import (
    append_rest_candidates,
    cut_end_candidates,
    remove_one_rest_candidates,
)
from app.domain.review.rule_checks.rhythm.voice_fit import fit_of_reading, total_length
from app.domain.score.basics.duration import Duration, NoteValue
from app.domain.score.basics.provenance import EventReading, NoteReading
from app.domain.score.model.events import (
    Chord,
    Note,
    Rest,
    alternatives_that_can_replace,
    notes_and_rests_of_event,
)
from app.domain.score.views.timed_events import TimedEvent

MAXIMUM_OFFERED_FIXES = 3

_DOT_COUNTS_OFFERED = (0, 1)
_ALL_DURATIONS = tuple(
    Duration(note_value=note_value, dots=dots)
    for note_value in NoteValue
    for dots in _DOT_COUNTS_OFFERED
)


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
        *append_rest_candidates(voice),
        *remove_one_rest_candidates(voice),
    ]
    if len(candidates) == 0:
        candidates = cut_end_candidates(voice)
    candidates.sort(key=lambda candidate: candidate.rank(voice.reference_rhythms))
    distinct_candidates: dict[tuple[VoiceContent, ...], Candidate] = {}
    for candidate in candidates:
        distinct_candidates.setdefault(candidate.resulting_events, candidate)
    offered_candidates = list(distinct_candidates.values())[:MAXIMUM_OFFERED_FIXES]
    return _fixes_with_distinct_descriptions(offered_candidates)


def _fixes_with_distinct_descriptions(
    candidates: Sequence[Candidate],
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


def _content_with_reading(*, timed_event: TimedEvent, reading_at: ReadingAt) -> VoiceContent:
    """The event after one of its elements is read differently; a chord shares its duration."""
    contents: list[EventReading] = []
    for element in notes_and_rests_of_event(timed_event.event):
        if element.element_id == reading_at.element.element_id:
            contents.append(reading_at.reading)
            continue
        content = reading_of(element)
        if isinstance(reading_at.reading, NoteReading):
            content = replace(content, duration=reading_at.reading.duration)
        contents.append(content)
    return tuple(contents)


def _candidate_for_reading(
    *, voice: VoiceToFix, reading_at: ReadingAt, description: str
) -> Candidate | None:
    """The candidate that reads one element differently, if the voice then fills the measure."""
    fits = current_fits(voice)
    old_length = fits[reading_at.event_position].length
    new_fit = fit_of_reading(reading=reading_at.reading, measure_length=voice.measure_length)
    fits[reading_at.event_position] = new_fit
    if not fills_measure(fits=fits, voice=voice):
        return None
    edit = ReplaceEvent(element_id=reading_at.element.element_id, replacement=reading_at.reading)
    content = current_content(voice)
    timed_event = voice.events[reading_at.event_position]
    content[reading_at.event_position] = _content_with_reading(
        timed_event=timed_event, reading_at=reading_at
    )
    return Candidate(
        fix=SuggestedFix(description=description, edits=(edit,)),
        resulting_events=tuple(content),
        changed_position=reading_at.event_position + 1,
        resulting_lengths=lengths_of_fits(fits),
        changed_confidence=reading_at.element.provenance.confidence,
        change_size=abs(new_fit.length - old_length),
    )


def _alternative_reading_candidates(voice: VoiceToFix) -> list[Candidate]:
    """Try every alternative reading of every note and rest in place of its event.

    A fix on any note of a chord gives all its notes the new duration, so readings of one chord
    that change nothing but the duration count once per duration.
    """
    candidates: list[Candidate] = []
    chord_durations_seen: set[tuple[int, Duration]] = set()
    for event_position, timed_event in enumerate(voice.events):
        for element in notes_and_rests_of_event(timed_event.event):
            alternatives = alternatives_that_can_replace(element=element, event=timed_event.event)
            for alternative in alternatives:
                reading = alternative.reading
                candidate = _candidate_for_reading(
                    voice=voice,
                    reading_at=ReadingAt(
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


def _duration_change_candidates(voice: VoiceToFix) -> list[Candidate]:
    """Give one note, chord or rest the duration that makes the voice fill the measure."""
    fits = current_fits(voice)
    missing_length = voice.measure_length - total_length(fits)
    candidates: list[Candidate] = []
    for event_position, timed_event in enumerate(voice.events):
        needed_length = fits[event_position].length + missing_length
        duration = _duration_of_length(needed_length)
        if duration is None:
            continue
        # A chord has one duration: changing its first note changes all of them.
        element = notes_and_rests_of_event(timed_event.event)[0]
        reading = with_duration(element=element, duration=duration)
        if reading is None:
            continue
        candidate = _candidate_for_reading(
            voice=voice,
            reading_at=ReadingAt(event_position=event_position, element=element, reading=reading),
            description=(
                f"Make the {describe_element(element)} at position {event_position + 1} "
                f"{with_article(describe_duration(duration))}"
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

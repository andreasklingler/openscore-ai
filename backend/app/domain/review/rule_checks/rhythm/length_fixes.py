"""Fixes that change which events a voice holds: add a rest, remove a rest or cut its end."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from itertools import chain

from app.domain.review.model.edits.note_edit_types import AppendRest, RemoveEvent
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.issues.review_issue import SuggestedFix
from app.domain.review.rule_checks.basics.descriptions import describe_duration
from app.domain.review.rule_checks.rhythm.fix_candidates import (
    Candidate,
    VoiceContent,
    VoiceToFix,
    content_with_last_tie_removed,
    current_content,
    current_fits,
    describe_element,
    fills_measure,
    lengths_of_fits,
    ties_to_remove_at_end,
    with_article,
)
from app.domain.review.rule_checks.rhythm.voice_fit import (
    EventFit,
    fit_of_timed_event,
    total_length,
)
from app.domain.score.basics.duration import Duration, NoteValue
from app.domain.score.basics.element_id import ElementId, element_id_from_text
from app.domain.score.basics.provenance import RestReading
from app.domain.score.model.events import Rest, notes_and_rests_of_event
from app.domain.score.views.timed_events import TimedEvent

_REST_DURATIONS_LONGEST_FIRST = tuple(Duration(note_value=note_value) for note_value in NoteValue)

_CONFIDENCE_WHEN_NOTHING_IS_CHANGED = 1.0


def append_rest_candidates(voice: VoiceToFix) -> list[Candidate]:
    """Fill the end of a short voice with rests."""
    fits = current_fits(voice)
    missing_length = voice.measure_length - total_length(fits)
    if missing_length <= 0:
        return []
    rest_durations = _rest_durations_filling(missing_length)
    edits: list[ScoreEdit] = [*ties_to_remove_at_end(voice.events)]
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
    if not fills_measure(fits=new_fits, voice=voice):
        return []
    rest_words = " and ".join(_describe_new_rest(duration) for duration in rest_durations)
    added_events: list[VoiceContent] = [
        (RestReading(duration=duration),) for duration in rest_durations
    ]
    return [
        Candidate(
            fix=SuggestedFix(description=f"Add {rest_words} at the end", edits=tuple(edits)),
            resulting_events=(
                *content_with_last_tie_removed(current_content(voice)),
                *added_events,
            ),
            resulting_lengths=lengths_of_fits(new_fits),
            changed_confidence=_CONFIDENCE_WHEN_NOTHING_IS_CHANGED,
            change_size=missing_length,
        )
    ]


def _unused_rest_ids(*, voice: VoiceToFix, count: int) -> tuple[ElementId, ...]:
    """Ids for new rests; the voice may already hold rests an earlier fix added."""
    elements = chain.from_iterable(
        notes_and_rests_of_event(timed_event.event) for timed_event in voice.events
    )
    used_ids = {element.element_id for element in elements}
    rest_ids: list[ElementId] = []
    rest_number = 1
    while len(rest_ids) < count:
        rest_id = element_id_from_text(f"{voice.measure_id}-v{voice.voice_number}-fix{rest_number}")
        is_free = rest_id not in used_ids
        if is_free:
            rest_ids.append(rest_id)
        rest_number += 1
    return tuple(rest_ids)


def _describe_new_rest(duration: Duration) -> str:
    return f"{with_article(describe_duration(duration))} rest"


def _rest_durations_filling(length: Fraction) -> tuple[Duration, ...]:
    """Undotted rests, longest first, as far as they fit into `length`."""
    remaining_length = length
    durations: list[Duration] = []
    for duration in _REST_DURATIONS_LONGEST_FIRST:
        while duration.length() <= remaining_length:
            durations.append(duration)
            remaining_length -= duration.length()
    return tuple(durations)


def remove_one_rest_candidates(voice: VoiceToFix) -> list[Candidate]:
    """Drop one rest, if the voice then fills the measure.

    A tie into the rest goes too. A tie from the measure before into a first rest is not seen
    here; the tie check reports it if it then leads to a different pitch.
    """
    candidates: list[Candidate] = []
    for event_position, rest in _rests_of(voice):
        candidate = _rest_removal_candidate(voice=voice, event_position=event_position, rest=rest)
        if candidate is not None:
            candidates.append(candidate)
    return candidates


def _rests_of(voice: VoiceToFix) -> Iterator[tuple[int, Rest]]:
    """The rests of a voice, each with its position."""
    for event_position, timed_event in enumerate(voice.events):
        if isinstance(timed_event.event, Rest):
            yield event_position, timed_event.event


def _rest_removal_candidate(
    *, voice: VoiceToFix, event_position: int, rest: Rest
) -> Candidate | None:
    fits = current_fits(voice)
    removed_fit = fits.pop(event_position)
    if not fills_measure(fits=fits, voice=voice):
        return None
    description = f"Remove the {describe_element(rest)} at position {event_position + 1}"
    edits: tuple[ScoreEdit, ...] = (
        *ties_to_remove_at_end(voice.events[:event_position]),
        RemoveEvent(element_id=rest.element_id),
    )
    content = current_content(voice)
    content = [
        *content_with_last_tie_removed(content[:event_position]),
        *content[event_position + 1 :],
    ]
    return Candidate(
        fix=SuggestedFix(description=description, edits=edits),
        resulting_events=tuple(content),
        changed_position=event_position + 1,
        resulting_lengths=lengths_of_fits(fits),
        changed_confidence=rest.provenance.confidence,
        change_size=removed_fit.length,
    )


def _events_to_cut(voice: VoiceToFix) -> int:
    """How many events must go from the end until the rest is no longer than the measure."""
    fits = current_fits(voice)
    kept_count = len(fits)
    while kept_count > 1 and total_length(fits[:kept_count]) > voice.measure_length:
        kept_count -= 1
    return len(fits) - kept_count


def cut_end_candidates(voice: VoiceToFix) -> list[Candidate]:
    """For a long voice no single change can mend: remove from the end, then fill with rests."""
    cut_count = _events_to_cut(voice)
    if cut_count == 0:
        return []
    cut = _Cut(voice=voice, count=cut_count)
    if fills_measure(fits=current_fits(cut.shorter_voice), voice=voice):
        return [_cut_candidate(cut)]
    return _cut_and_fill_candidates(cut)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Cut:
    """The removal of the last events of a voice."""

    voice: VoiceToFix
    count: int

    @property
    def kept_events(self) -> tuple[TimedEvent, ...]:
        return self.voice.events[: -self.count]

    @property
    def shorter_voice(self) -> VoiceToFix:
        return replace(self.voice, events=self.kept_events)

    @property
    def removed_events(self) -> tuple[TimedEvent, ...]:
        return self.voice.events[-self.count :]

    @property
    def removals(self) -> list[ScoreEdit]:
        return [
            RemoveEvent(element_id=notes_and_rests_of_event(timed_event.event)[0].element_id)
            for timed_event in self.removed_events
        ]

    @property
    def length(self) -> Fraction:
        return total_length([fit_of_timed_event(event) for event in self.removed_events])


def _cut_candidate(cut: _Cut) -> Candidate:
    """What is left fills the measure by itself."""
    shorter_voice = cut.shorter_voice
    edits = (*cut.removals, *ties_to_remove_at_end(cut.kept_events))
    return Candidate(
        fix=SuggestedFix(description=_describe_cut(cut.removed_events), edits=edits),
        resulting_events=tuple(content_with_last_tie_removed(current_content(shorter_voice))),
        resulting_lengths=lengths_of_fits(current_fits(shorter_voice)),
        changed_confidence=_CONFIDENCE_WHEN_NOTHING_IS_CHANGED,
        change_size=cut.length,
    )


def _cut_and_fill_candidates(cut: _Cut) -> list[Candidate]:
    """Rests can only be added if they fit the gap; otherwise there is no whole fix."""
    description = _describe_cut(cut.removed_events)
    return [
        replace(
            fill,
            fix=SuggestedFix(
                description=f"{description}, then {fill.fix.description.lower()}",
                edits=(*cut.removals, *fill.fix.edits),
            ),
            change_size=cut.length,
        )
        for fill in append_rest_candidates(cut.shorter_voice)
    ]


def _describe_cut(removed_events: Sequence[TimedEvent]) -> str:
    """Count the notes of a removed chord one by one, so nothing disappears unannounced."""
    removed_count = sum(
        len(notes_and_rests_of_event(timed_event.event)) for timed_event in removed_events
    )
    if removed_count == 1:
        return "Remove the last note or rest"
    return f"Remove the last {removed_count} notes and rests"

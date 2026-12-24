"""A score reduced to what is compared with an answer key: parts, voice lines and events."""

from dataclasses import dataclass, field
from enum import StrEnum
from fractions import Fraction
from typing import assert_never

from app.domain.comparison.flagged_elements import FlaggedElements
from app.domain.comparison.flags import FlagSource
from app.domain.comparison.mark_comparison import ComparedMark, compared_marks_of_part
from app.domain.score.basics.pitch import Pitch
from app.domain.score.basics.score_position import FIRST_MEASURE_INDEX
from app.domain.score.model.events import Chord, Note, Rest, notes_and_rests_of_event
from app.domain.score.model.measure import FIRST_VOICE_NUMBER
from app.domain.score.model.score import Part, Score
from app.domain.score.views.timed_events import (
    TimedEvent,
    TimedVoiceInMeasure,
    TimedVoiceLine,
    timed_events,
)
from app.domain.shared.validation import InvalidDomainValueError, require_at_least, require_unique


class ComparedEventKind(StrEnum):
    """Whether a compared event is a note, a rest or a chord."""

    NOTE = "note"
    REST = "rest"
    CHORD = "chord"


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedEvent:
    """A note, rest or chord reduced to what the evaluation compares.

    Ties are ignored in v1: tied notes stay separate events, as written.

    Attributes:
        kind: Note, rest or chord.
        pitch: The written pitch of a note; `None` for a rest or chord.
        length: How long the event lasts, as a fraction of a whole note. A full-measure rest
            lasts the measure's length.
        chord_pitches: The set of written pitches of a chord; empty for a note or rest.
        flagged_by: The parts of the review that flag the event; not compared.
    """

    kind: ComparedEventKind
    pitch: Pitch | None
    length: Fraction
    chord_pitches: frozenset[Pitch] = frozenset()
    flagged_by: frozenset[FlagSource] = field(default=frozenset(), compare=False)

    def __post_init__(self) -> None:
        """Check the pitches that the kind allows and that the length is positive."""
        is_note = self.kind == ComparedEventKind.NOTE
        has_pitch = self.pitch is not None
        if is_note and not has_pitch:
            message = "a note must have a pitch"
            raise InvalidDomainValueError(message)
        if not is_note and has_pitch:
            message = f"a {self.kind} must not have a pitch"
            raise InvalidDomainValueError(message)
        is_chord = self.kind == ComparedEventKind.CHORD
        if is_chord != bool(self.chord_pitches):
            message = "a chord, and only a chord, must have chord pitches"
            raise InvalidDomainValueError(message)
        if self.length <= 0:
            message = f"length must be positive, got {self.length}"
            raise InvalidDomainValueError(message)


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedVoiceInMeasure:
    """The compared events of one voice in one measure.

    Attributes:
        measure_index: The measure, counted from 0, the same in every part.
        events: The events in time order.
    """

    measure_index: int
    events: tuple[ComparedEvent, ...]

    def __post_init__(self) -> None:
        """Check that the measure index is counted from 0."""
        require_at_least(
            field_name="measure_index", value=self.measure_index, minimum=FIRST_MEASURE_INDEX
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedVoiceLine:
    """One voice line of a part: its voice in each measure that has one.

    Attributes:
        voice_number: The voice number the line is paired by, counted from 1.
        measures: The voice in each measure that has one, in measure order.
    """

    voice_number: int
    measures: tuple[ComparedVoiceInMeasure, ...]

    def __post_init__(self) -> None:
        """Check the voice number and that the measures are in order, each once."""
        require_at_least(
            field_name="voice_number", value=self.voice_number, minimum=FIRST_VOICE_NUMBER
        )
        measure_indexes = [voice_in_measure.measure_index for voice_in_measure in self.measures]
        if measure_indexes != sorted(set(measure_indexes)):
            message = f"measure indexes must be increasing, got {measure_indexes}"
            raise InvalidDomainValueError(message)

    def events(self) -> tuple[ComparedEvent, ...]:
        """The events of all measures, in order."""
        return tuple(
            event for voice_in_measure in self.measures for event in voice_in_measure.events
        )

    def events_in_measures(self, measure_indexes: frozenset[int]) -> tuple[ComparedEvent, ...]:
        """The events of the given measures, in order."""
        measures_wanted = [
            voice_in_measure
            for voice_in_measure in self.measures
            if voice_in_measure.measure_index in measure_indexes
        ]
        return tuple(
            event for voice_in_measure in measures_wanted for event in voice_in_measure.events
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedPart:
    """One part reduced to what the evaluation compares.

    Attributes:
        name: The part name, shown in the report next to the part number.
        voice_lines: The voice lines, each voice number at most once.
        marks: Dynamics, slurs and the other marks of the part.
        staff_count: The staves the part is written on. A part on one staff may be shared by two
            singers, see `app.domain.comparison.singer_lines`.
        is_split_half: Whether the part is one of the two that a shared staff was split into.
    """

    name: str
    voice_lines: tuple[ComparedVoiceLine, ...]
    marks: tuple[ComparedMark, ...] = ()
    staff_count: int = 1
    is_split_half: bool = False

    def __post_init__(self) -> None:
        """Check that voice numbers are unique."""
        voice_numbers = [voice_line.voice_number for voice_line in self.voice_lines]
        require_unique(field_name="voice numbers", values=voice_numbers)

    def events_in_measures(self, measure_indexes: frozenset[int]) -> tuple[ComparedEvent, ...]:
        """The events of the given measures, voice line after voice line."""
        ordered_voice_lines = sorted(self.voice_lines, key=lambda line: line.voice_number)
        return tuple(
            event
            for voice_line in ordered_voice_lines
            for event in voice_line.events_in_measures(measure_indexes)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedScore:
    """A score reduced to what the evaluation compares.

    Attributes:
        measure_count: How many measures each part has.
        parts: The parts in score order; parts are paired by their place in this tuple.
    """

    measure_count: int
    parts: tuple[ComparedPart, ...]

    def __post_init__(self) -> None:
        """Check the measure count."""
        require_at_least(field_name="measure_count", value=self.measure_count, minimum=0)

    def event_count(self) -> int:
        """Count the events of every voice line of every part."""
        return sum(
            len(voice_line.events()) for part in self.parts for voice_line in part.voice_lines
        )


def compared_score_from_score(
    score: Score, *, flagged: FlaggedElements | None = None
) -> ComparedScore:
    """Reduce a transcribed score to its compared parts and voice lines.

    Uses the timed events, so a full-measure rest gets the measure's real length.

    Args:
        score: The assembled score, with any number of parts.
        flagged: The notes and rests the review flags; none if left out.

    Returns:
        The measure count and the compared parts, in score order.
    """
    elements_flagged: FlaggedElements = {} if flagged is None else flagged
    compared_parts = tuple(
        _compared_part_from_part(part=part, flagged=elements_flagged) for part in score.parts
    )
    measure_count = len(score.parts[0].measures)
    return ComparedScore(measure_count=measure_count, parts=compared_parts)


def _compared_part_from_part(*, part: Part, flagged: FlaggedElements) -> ComparedPart:
    voice_lines = tuple(
        _compared_voice_line_from_timed_line(timed_line=timed_line, flagged=flagged)
        for timed_line in timed_events(part)
    )
    staff_numbers = {voice.staff_number for measure in part.measures for voice in measure.voices}
    return ComparedPart(
        name=part.name,
        voice_lines=voice_lines,
        marks=compared_marks_of_part(part),
        staff_count=len(staff_numbers),
        is_split_half=part.shares_staff_with is not None,
    )


def _compared_voice_line_from_timed_line(
    *, timed_line: TimedVoiceLine, flagged: FlaggedElements
) -> ComparedVoiceLine:
    compared_measures = tuple(
        _compared_voice_in_measure(voice_in_measure=voice_in_measure, flagged=flagged)
        for voice_in_measure in timed_line.measures
    )
    return ComparedVoiceLine(voice_number=timed_line.voice_number, measures=compared_measures)


def _compared_voice_in_measure(
    *, voice_in_measure: TimedVoiceInMeasure, flagged: FlaggedElements
) -> ComparedVoiceInMeasure:
    events = tuple(
        _compared_event_from_timed_event(timed_event=timed, flagged=flagged)
        for timed in voice_in_measure.events
    )
    return ComparedVoiceInMeasure(measure_index=voice_in_measure.measure_index, events=events)


def _compared_event_from_timed_event(
    *, timed_event: TimedEvent, flagged: FlaggedElements
) -> ComparedEvent:
    event = timed_event.event
    flagged_by = frozenset(
        source
        for note_or_rest in notes_and_rests_of_event(event)
        for source in flagged.get(note_or_rest.element_id, frozenset())
    )
    match event:
        case Note():
            return ComparedEvent(
                kind=ComparedEventKind.NOTE,
                pitch=event.pitch,
                length=timed_event.length,
                flagged_by=flagged_by,
            )
        case Rest():
            return ComparedEvent(
                kind=ComparedEventKind.REST,
                pitch=None,
                length=timed_event.length,
                flagged_by=flagged_by,
            )
        case Chord():
            return ComparedEvent(
                kind=ComparedEventKind.CHORD,
                pitch=None,
                length=timed_event.length,
                chord_pitches=frozenset(note.pitch for note in event.notes),
                flagged_by=flagged_by,
            )
        case _:
            assert_never(event)

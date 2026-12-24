"""How loud a part plays at each moment, from its dynamics and hairpins, as MIDI velocities.

A dynamic holds until the next one; a hairpin moves gradually from the level at its start to
the dynamic it leads to, or one step up or down where none is written.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.marks.directions import (
    Dynamic,
    DynamicMark,
)
from app.domain.score.marks.spanners import (
    SpannerKind,
)
from app.domain.score.model.score import (
    Part,
)

_TARGET_REACH = Fraction(1)
"""How long after its end a hairpin looks for the dynamic it leads to, in whole notes."""

UNMARKED_VELOCITY = 90
"""Played where no dynamic is written yet; music21's own default, and the level of `mf`."""

_LASTING_VELOCITY_BY_DYNAMIC: Mapping[Dynamic, int] = {
    Dynamic.PPP: 20,
    Dynamic.PP: 35,
    Dynamic.P: 50,
    Dynamic.MP: 70,
    Dynamic.MF: UNMARKED_VELOCITY,
    Dynamic.F: 105,
    Dynamic.FF: 115,
    Dynamic.FFF: 125,
}
_VELOCITY_STEPS = tuple(sorted(_LASTING_VELOCITY_BY_DYNAMIC.values()))

_SUDDEN_VELOCITY_BY_DYNAMIC: Mapping[Dynamic, int] = {
    Dynamic.SF: 115,
    Dynamic.SFZ: 115,
    Dynamic.FP: 105,
}
"""The accents: they sound only on the notes starting where they stand."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TimeSpan:
    """When a note or rest starts and ends, in whole notes from the start of the score."""

    start: Fraction
    end: Fraction


@dataclass(frozen=True, slots=True, kw_only=True)
class LevelChange:
    """From this time on, notes play at this velocity."""

    time: Fraction
    velocity: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Ramp:
    """A hairpin as a gradual change from one level to another."""

    span: TimeSpan
    start_velocity: int
    end_velocity: int

    def velocity_at(self, time: Fraction) -> int:
        """The velocity part of the way through the hairpin."""
        share = (time - self.span.start) / (self.span.end - self.span.start)
        return round(self.start_velocity + share * (self.end_velocity - self.start_velocity))


@dataclass(frozen=True, slots=True, kw_only=True)
class Loudness:
    """The velocities of one part over time."""

    level_changes: tuple[LevelChange, ...]
    ramps: tuple[Ramp, ...]
    sudden_velocities: Mapping[Fraction, int]

    def velocity_at(self, time: Fraction) -> int:
        """Return the velocity of a note that starts at this time."""
        sudden_velocity = self.sudden_velocities.get(time)
        if sudden_velocity is not None:
            return sudden_velocity
        for ramp in self.ramps:
            if ramp.span.start <= time < ramp.span.end:
                return ramp.velocity_at(time)
        return _level_at(level_changes=self.level_changes, time=time)


@dataclass(frozen=True, slots=True, kw_only=True)
class PartTimes:
    """Where the measures and elements of a part lie in time."""

    measure_start_times: tuple[Fraction, ...]
    element_spans: Mapping[ElementId, TimeSpan]


@dataclass(frozen=True, slots=True, kw_only=True)
class _TimedDynamic:
    time: Fraction
    dynamic: Dynamic


@dataclass(frozen=True, slots=True, kw_only=True)
class _TimedHairpin:
    kind: SpannerKind
    span: TimeSpan


def loudness_of_part(*, part: Part, part_times: PartTimes) -> Loudness:
    """Work out how loud a part plays at each moment.

    Args:
        part: The part whose dynamics and hairpins to follow, on all of its staves.
        part_times: Where its measures and elements lie in time.

    Returns:
        The velocities over time.
    """
    dynamics = _timed_dynamics(part=part, part_times=part_times)
    written_changes = _written_changes(dynamics)
    ramps: list[Ramp] = []
    hairpin_end_changes: list[LevelChange] = []
    for hairpin in _timed_hairpins(part=part, part_times=part_times):
        # A written dynamic comes last, so it wins over a hairpin ending at the same time.
        known_changes = [*hairpin_end_changes, *written_changes]
        ramp = _ramp_of_hairpin(hairpin=hairpin, level_changes=known_changes)
        ramps.append(ramp)
        hairpin_end_changes.append(LevelChange(time=ramp.span.end, velocity=ramp.end_velocity))
    sudden_velocities = {
        timed.time: _SUDDEN_VELOCITY_BY_DYNAMIC[timed.dynamic]
        for timed in dynamics
        if timed.dynamic in _SUDDEN_VELOCITY_BY_DYNAMIC
    }
    return Loudness(
        level_changes=(*hairpin_end_changes, *written_changes),
        ramps=tuple(ramps),
        sudden_velocities=sudden_velocities,
    )


def _timed_dynamics(*, part: Part, part_times: PartTimes) -> list[_TimedDynamic]:
    return [
        _TimedDynamic(time=measure_start + direction.place.offset, dynamic=direction.dynamic)
        for measure, measure_start in zip(
            part.measures, part_times.measure_start_times, strict=True
        )
        for direction in measure.directions
        if isinstance(direction, DynamicMark)
    ]


def _written_changes(dynamics: list[_TimedDynamic]) -> list[LevelChange]:
    """The levels that the written dynamics set from their place on."""
    changes = [
        LevelChange(time=timed.time, velocity=_LASTING_VELOCITY_BY_DYNAMIC[timed.dynamic])
        for timed in dynamics
        if timed.dynamic in _LASTING_VELOCITY_BY_DYNAMIC
    ]
    # `fp` is loud on its note and soft from then on.
    changes += [
        LevelChange(time=timed.time, velocity=_LASTING_VELOCITY_BY_DYNAMIC[Dynamic.P])
        for timed in dynamics
        if timed.dynamic is Dynamic.FP
    ]
    return changes


def _timed_hairpins(*, part: Part, part_times: PartTimes) -> list[_TimedHairpin]:
    """The hairpins with both ends among the sounding elements, in time order.

    A hairpin reaches to the start of its end note; on a single note, over that note.
    """
    hairpins: list[_TimedHairpin] = []
    for spanner in part.spanners:
        start_span = part_times.element_spans.get(spanner.start_element_id)
        end_span = part_times.element_spans.get(spanner.end_element_id)
        if spanner.kind is SpannerKind.SLUR or start_span is None or end_span is None:
            continue
        is_one_note = spanner.start_element_id == spanner.end_element_id
        end_time = end_span.end if is_one_note else end_span.start
        if end_time > start_span.start:
            span = TimeSpan(start=start_span.start, end=end_time)
            hairpins.append(_TimedHairpin(kind=spanner.kind, span=span))
    return sorted(hairpins, key=lambda hairpin: hairpin.span.start)


def _ramp_of_hairpin(*, hairpin: _TimedHairpin, level_changes: list[LevelChange]) -> Ramp:
    """Turn a hairpin into a ramp. A dynamic written inside it ends it early and is its target."""
    start, end = hairpin.span.start, hairpin.span.end
    start_velocity = _level_at(level_changes=level_changes, time=start)
    is_louder = hairpin.kind is SpannerKind.CRESCENDO
    inside = [change for change in level_changes if start < change.time < end]
    if inside:
        end = min(change.time for change in inside)
    nearby = sorted(
        (change for change in level_changes if end <= change.time <= end + _TARGET_REACH),
        key=lambda change: change.time,
    )
    if nearby and _leads_to(start=start_velocity, target=nearby[0].velocity, is_louder=is_louder):
        end_velocity = nearby[0].velocity
    else:
        end_velocity = _one_step_from(velocity=start_velocity, is_louder=is_louder)
    return Ramp(
        span=TimeSpan(start=start, end=end),
        start_velocity=start_velocity,
        end_velocity=end_velocity,
    )


def _leads_to(*, start: int, target: int, is_louder: bool) -> bool:
    return target > start if is_louder else target < start


def _one_step_from(*, velocity: int, is_louder: bool) -> int:
    if is_louder:
        return next((step for step in _VELOCITY_STEPS if step > velocity), _VELOCITY_STEPS[-1])
    softer_steps = [step for step in _VELOCITY_STEPS if step < velocity]
    return softer_steps[-1] if softer_steps else _VELOCITY_STEPS[0]


def _level_at(*, level_changes: Sequence[LevelChange], time: Fraction) -> int:
    """The velocity of the latest change at or before a time; the last listed wins a tie."""
    earlier_changes = [change for change in level_changes if change.time <= time]
    if not earlier_changes:
        return UNMARKED_VELOCITY
    latest_time = max(change.time for change in earlier_changes)
    return [change for change in earlier_changes if change.time == latest_time][-1].velocity

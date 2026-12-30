"""One part written for another instrument: it sounds the same, with that instrument's notes."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from types import MappingProxyType

from app.domain.score.basics.instrument import Instrument
from app.domain.score.basics.signatures import FIRST_STAFF_NUMBER, Clef, StaffClef
from app.domain.score.derived.moved_part import part_moved_by
from app.domain.score.instruments.instrument_ranges import may_sound_otherwise
from app.domain.score.instruments.instrument_transposition import (
    InstrumentKey,
    transposition_of_instrument,
)
from app.domain.score.instruments.transposition import Interval, Transposition
from app.domain.score.marks.directions import ClefChange
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Part, part_with_measures
from app.domain.score.views.staff_numbers import staff_numbers_of_part


class InstrumentChoice(StrEnum):
    """The instruments a part can be rewritten for."""

    FLUTE = "flute"
    OBOE = "oboe"
    CLARINET_IN_B_FLAT = "clarinet_in_b_flat"
    ALTO_SAXOPHONE = "alto_saxophone"
    TENOR_SAXOPHONE = "tenor_saxophone"
    HORN_IN_F = "horn_in_f"
    TRUMPET_IN_B_FLAT = "trumpet_in_b_flat"
    TROMBONE = "trombone"
    BASSOON = "bassoon"
    VIOLIN = "violin"
    VIOLA = "viola"
    CELLO = "cello"
    DOUBLE_BASS = "double_bass"


@dataclass(frozen=True, slots=True, kw_only=True)
class _Writing:
    """How music is written for one instrument."""

    name: str
    instrument: Instrument
    clef: Clef = Clef.TREBLE
    key: InstrumentKey | None = None


_WRITINGS: Mapping[InstrumentChoice, _Writing] = MappingProxyType(
    {
        InstrumentChoice.FLUTE: _Writing(name="flute", instrument=Instrument.FLUTE),
        InstrumentChoice.OBOE: _Writing(name="oboe", instrument=Instrument.OBOE),
        InstrumentChoice.CLARINET_IN_B_FLAT: _Writing(
            name="clarinet in B♭",
            instrument=Instrument.CLARINET,
            clef=Clef.TREBLE,
            key=InstrumentKey.B_FLAT,
        ),
        InstrumentChoice.ALTO_SAXOPHONE: _Writing(
            name="alto saxophone",
            instrument=Instrument.SAXOPHONE,
            clef=Clef.TREBLE,
            key=InstrumentKey.E_FLAT,
        ),
        InstrumentChoice.TENOR_SAXOPHONE: _Writing(
            name="tenor saxophone",
            instrument=Instrument.SAXOPHONE,
            clef=Clef.TREBLE,
            key=InstrumentKey.B_FLAT,
        ),
        InstrumentChoice.HORN_IN_F: _Writing(
            name="horn in F", instrument=Instrument.HORN, clef=Clef.TREBLE, key=InstrumentKey.F
        ),
        InstrumentChoice.TRUMPET_IN_B_FLAT: _Writing(
            name="trumpet in B♭",
            instrument=Instrument.TRUMPET,
            clef=Clef.TREBLE,
            key=InstrumentKey.B_FLAT,
        ),
        InstrumentChoice.TROMBONE: _Writing(
            name="trombone", instrument=Instrument.TROMBONE, clef=Clef.BASS
        ),
        InstrumentChoice.BASSOON: _Writing(
            name="bassoon", instrument=Instrument.BASSOON, clef=Clef.BASS
        ),
        InstrumentChoice.VIOLIN: _Writing(name="violin", instrument=Instrument.VIOLIN),
        InstrumentChoice.VIOLA: _Writing(name="viola", instrument=Instrument.VIOLA, clef=Clef.ALTO),
        InstrumentChoice.CELLO: _Writing(name="cello", instrument=Instrument.CELLO, clef=Clef.BASS),
        InstrumentChoice.DOUBLE_BASS: _Writing(
            name="double bass", instrument=Instrument.DOUBLE_BASS, clef=Clef.BASS
        ),
    }
)


def can_be_written_for_another_instrument(part: Part) -> bool:
    """Whether the part is on one staff and it is known how it sounds."""
    is_on_one_staff = len(staff_numbers_of_part(part)) == 1
    is_sound_unknown = may_sound_otherwise(
        instrument=part.instrument, transposition=part.transposition
    )
    return is_on_one_staff and not is_sound_unknown


def part_for_instrument(*, part: Part, choice: InstrumentChoice) -> Part:
    """The notes change so that the instrument sounds what the part sounds; clef and key follow.

    Args:
        part: A part that `can_be_written_for_another_instrument`.
        choice: The instrument to write for.

    Returns:
        The rewritten part, named after both, with the same element ids.
    """
    writing = _WRITINGS[choice]
    transposition = transposition_of_instrument(writing.instrument, key=writing.key)
    interval = _interval_between_written_notes(old=part.transposition, new=transposition)
    moved_part = part_moved_by(part=part, interval=interval)
    moved_part = replace(
        moved_part,
        name=f"{part.name} for {writing.name}",
        voice_type=None,
        voice_line_types=(),
        shares_staff_with=None,
        instrument=writing.instrument,
        transposition=transposition,
    )
    return _part_in_clef(part=moved_part, clef=writing.clef)


def _interval_between_written_notes(
    *, old: Transposition | None, new: Transposition | None
) -> Interval:
    """From what is written now to what the new instrument reads for the same sound."""
    # Written notes plus the transposition give the sound, before and after the rewrite.
    old_sounding = _sounding_interval(old)
    new_sounding = _sounding_interval(new)
    return Interval(
        diatonic_steps=old_sounding.diatonic_steps - new_sounding.diatonic_steps,
        semitones=old_sounding.semitones - new_sounding.semitones,
    )


def _sounding_interval(transposition: Transposition | None) -> Interval:
    if transposition is None:
        return Interval(diatonic_steps=0, semitones=0)
    return Interval(diatonic_steps=transposition.diatonic_steps, semitones=transposition.semitones)


def _part_in_clef(*, part: Part, clef: Clef) -> Part:
    """One clef from the first bar to the last."""
    first_clef = StaffClef(staff_number=FIRST_STAFF_NUMBER, clef=clef)
    measures = [_measure_without_clefs(measure) for measure in part.measures]
    measures[0] = replace(measures[0], printed_clefs=(first_clef,))
    return part_with_measures(part=part, measures=tuple(measures))


def _measure_without_clefs(measure: Measure) -> Measure:
    directions = tuple(
        direction for direction in measure.directions if not isinstance(direction, ClefChange)
    )
    return replace(measure, printed_clefs=(), directions=directions)

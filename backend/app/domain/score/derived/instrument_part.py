"""One part written for another instrument: it sounds the same, with that instrument's notes."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from types import MappingProxyType

from app.domain.score.basics.instrument import Instrument
from app.domain.score.basics.signatures import FIRST_STAFF_NUMBER, Clef, StaffClef
from app.domain.score.derived.moved_part import part_moved_by
from app.domain.score.instruments.instrument_transposition import (
    InstrumentKey,
    transposition_of_instrument,
)
from app.domain.score.instruments.transposition import Interval
from app.domain.score.marks.directions import ClefChange
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Part, part_with_measures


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
    clef: Clef
    key: InstrumentKey | None = None


def _writing(*, name: str, instrument: Instrument, clef: Clef = Clef.TREBLE) -> _Writing:
    return _Writing(name=name, instrument=instrument, clef=clef)


_WRITINGS: Mapping[InstrumentChoice, _Writing] = MappingProxyType(
    {
        InstrumentChoice.FLUTE: _writing(name="flute", instrument=Instrument.FLUTE),
        InstrumentChoice.OBOE: _writing(name="oboe", instrument=Instrument.OBOE),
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
        InstrumentChoice.TROMBONE: _writing(
            name="trombone", instrument=Instrument.TROMBONE, clef=Clef.BASS
        ),
        InstrumentChoice.BASSOON: _writing(
            name="bassoon", instrument=Instrument.BASSOON, clef=Clef.BASS
        ),
        InstrumentChoice.VIOLIN: _writing(name="violin", instrument=Instrument.VIOLIN),
        InstrumentChoice.VIOLA: _writing(name="viola", instrument=Instrument.VIOLA, clef=Clef.ALTO),
        InstrumentChoice.CELLO: _writing(name="cello", instrument=Instrument.CELLO, clef=Clef.BASS),
        InstrumentChoice.DOUBLE_BASS: _writing(
            name="double bass", instrument=Instrument.DOUBLE_BASS, clef=Clef.BASS
        ),
    }
)


def part_for_instrument(*, part: Part, choice: InstrumentChoice) -> Part:
    """The notes change so that the instrument sounds what the part sounds; clef and key follow.

    Args:
        part: A part on one staff.
        choice: The instrument to write for.

    Returns:
        The rewritten part, named after both, with the same element ids.
    """
    writing = _WRITINGS[choice]
    transposition = transposition_of_instrument(writing.instrument, key=writing.key)
    # Written plus the part's transposition sounds; the new written notes plus the new one too.
    old_steps = 0 if part.transposition is None else part.transposition.diatonic_steps
    old_semitones = 0 if part.transposition is None else part.transposition.semitones
    new_steps = 0 if transposition is None else transposition.diatonic_steps
    new_semitones = 0 if transposition is None else transposition.semitones
    interval = Interval(
        diatonic_steps=old_steps - new_steps, semitones=old_semitones - new_semitones
    )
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

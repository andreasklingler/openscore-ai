import pytest

from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.instruments.instrument_names import (
    instrument_from_label,
    instrument_key_from_label,
)
from app.domain.score.instruments.instrument_transposition import (
    InstrumentKey,
    transposition_of_instrument,
)
from app.domain.score.instruments.transposition import (
    Transposition,
)


@pytest.mark.parametrize(
    ("label", "instrument", "key"),
    [
        ("Trompete in B", Instrument.TRUMPET, InstrumentKey.B_FLAT),
        ("Trompeten in B 1.2.", Instrument.TRUMPET, InstrumentKey.B_FLAT),
        ("Horn 1 in F", Instrument.HORN, InstrumentKey.F),
        ("Hörner in Es", Instrument.HORN, InstrumentKey.E_FLAT),
        ("B-Trompete", Instrument.TRUMPET, InstrumentKey.B_FLAT),
        ("Es-Klarinette", Instrument.CLARINET, InstrumentKey.E_FLAT),
        ("Cl. Bb", Instrument.CLARINET, InstrumentKey.B_FLAT),
        ("Clarinet in B flat", Instrument.CLARINET, InstrumentKey.B_FLAT),
        ("Klar. A", Instrument.CLARINET, InstrumentKey.A),
        ("Trumpet in B♭", Instrument.TRUMPET, InstrumentKey.B_FLAT),
        ("Trompete", Instrument.TRUMPET, None),
        ("Cb", Instrument.DOUBLE_BASS, None),
        ("B\u266d Clarinet", Instrument.CLARINET, InstrumentKey.B_FLAT),
        ("Bb Trumpet", Instrument.TRUMPET, InstrumentKey.B_FLAT),
        ("B-flat Clarinet", Instrument.CLARINET, InstrumentKey.B_FLAT),
        ("E-flat Clarinet", Instrument.CLARINET, InstrumentKey.E_FLAT),
        ("Trumpet in B-flat", Instrument.TRUMPET, InstrumentKey.B_FLAT),
        ("Horn in E flat", Instrument.HORN, InstrumentKey.E_FLAT),
        ("Hörner 1/2 in F", Instrument.HORN, InstrumentKey.F),
        ("Horn 1, 2 in F", Instrument.HORN, InstrumentKey.F),
        ("Trompete 1 u. 2 in B", Instrument.TRUMPET, InstrumentKey.B_FLAT),
        ("Horn (F)", Instrument.HORN, InstrumentKey.F),
        ("Sopran in B", None, None),
        ("", None, None),
    ],
)
def test_a_label_names_the_instrument_and_its_key(
    label: str, instrument: Instrument | None, key: InstrumentKey | None
) -> None:
    assert instrument_from_label(label) == instrument
    assert instrument_key_from_label(label) == key


@pytest.mark.parametrize(
    ("instrument", "key", "semitones"),
    [
        (Instrument.TRUMPET, InstrumentKey.B_FLAT, -2),
        (Instrument.HORN, InstrumentKey.F, -7),
        (Instrument.HORN, InstrumentKey.C, -12),
        (Instrument.CLARINET, InstrumentKey.A, -3),
        (Instrument.SAXOPHONE, InstrumentKey.E_FLAT, -9),
        (Instrument.DOUBLE_BASS, None, -12),
        (Instrument.PICCOLO, InstrumentKey.C, 12),
        (Instrument.ENGLISH_HORN, InstrumentKey.F, -7),
    ],
)
def test_an_instrument_in_a_key_transposes(
    instrument: Instrument, key: InstrumentKey | None, semitones: int
) -> None:
    transposition = transposition_of_instrument(instrument, key=key)

    assert isinstance(transposition, Transposition)
    assert transposition.semitones == semitones


@pytest.mark.parametrize(
    ("instrument", "key"),
    [
        (Instrument.CLARINET, InstrumentKey.C),
        (Instrument.HORN, None),
        (Instrument.VIOLIN, InstrumentKey.B_FLAT),
        (Instrument.TROMBONE, InstrumentKey.B_FLAT),
        (None, InstrumentKey.F),
    ],
)
def test_other_instruments_and_missing_keys_sound_as_written(
    instrument: Instrument | None, key: InstrumentKey | None
) -> None:
    assert transposition_of_instrument(instrument, key=key) is None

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
)


@pytest.mark.parametrize(
    ("label", "instrument"),
    [
        ("Pno.", Instrument.PIANO),
        ("Klavier", Instrument.PIANO),
        ("Orgel", Instrument.ORGAN),
        ("Vl. II", Instrument.VIOLIN),
        ("Bass Clarinet", Instrument.BASS_CLARINET),
        ("Flöte 1", Instrument.FLUTE),
        ("Hörner", Instrument.HORN),
        ("Harmonium", Instrument.HARMONIUM),
        ("Celeste", Instrument.CELESTA),
        ("Akk.", Instrument.ACCORDION),
    ],
)
def test_instrument_is_recognised(label: str, instrument: Instrument) -> None:
    assert instrument_from_label(label) is instrument


@pytest.mark.parametrize("label", ["Sopran", "B.", "Bass", ""])
def test_singer_or_empty_label_names_no_instrument(label: str) -> None:
    assert instrument_from_label(label) is None


def test_a_handwritten_trumpet_abbreviation_keeps_its_key() -> None:
    assert instrument_from_label("I/II Tromp. B") is Instrument.TRUMPET
    assert instrument_key_from_label("I/II Tromp. B") is InstrumentKey.B_FLAT


@pytest.mark.parametrize("label", ["7/II Posaun.", "Tromb. 5"])
def test_a_misread_part_number_or_abbreviation_still_names_the_trombone(label: str) -> None:
    assert instrument_from_label(label) is Instrument.TROMBONE

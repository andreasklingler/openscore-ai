"""The rules for a part's voice line types, and who sings each voice line."""

from dataclasses import replace

import pytest

from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.instruments.voice_type import (
    VoiceLineType,
    VoiceType,
)
from app.domain.score.model.part_voice_types import (
    voice_type_of_voice_line,
    voice_types_of_part,
)
from app.domain.score.model.score import (
    Part,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from tests.unit.domain.sample_elements import sample_measure

SOPRANO_LINE = VoiceLineType(voice_number=1, voice_type=VoiceType.SOPRANO)


def plain_part(name: str) -> Part:
    measure = sample_measure(element_id="P1-pg1-m1", index=0)
    return Part(element_id=ElementId("P1"), name=name, measures=(measure,))


def test_voice_line_type_rejects_a_voice_number_below_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="voice_number"):
        VoiceLineType(voice_number=0, voice_type=VoiceType.ALTO)


def test_part_rejects_voice_line_types_together_with_a_voice_type_or_instrument() -> None:
    shared_part = replace(plain_part("S/A"), voice_line_types=(SOPRANO_LINE,))

    with pytest.raises(InvalidDomainValueError, match="voice line types"):
        replace(shared_part, voice_type=VoiceType.SOPRANO)
    with pytest.raises(InvalidDomainValueError, match="voice line types"):
        replace(shared_part, instrument=Instrument.ORGAN)


def test_part_rejects_two_voice_line_types_for_one_voice() -> None:
    with pytest.raises(InvalidDomainValueError, match="voice line type numbers"):
        replace(plain_part("S/A"), voice_line_types=(SOPRANO_LINE, SOPRANO_LINE))


def test_a_voice_line_without_an_entry_in_a_shared_part_has_no_voice_type() -> None:
    shared_part = replace(plain_part("Soprano"), voice_line_types=(SOPRANO_LINE,))

    assert voice_type_of_voice_line(part=shared_part, voice_number=2) is None
    assert voice_types_of_part(shared_part) == (VoiceType.SOPRANO,)

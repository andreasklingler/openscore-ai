import pytest

from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.signatures import Clef, StaffClef
from app.domain.score.model.measure import Measure
from app.domain.shared.validation import InvalidDomainValueError
from tests.unit.domain.sample_elements import sample_provenance, sample_voice

TREBLE_ON_STAFF_ONE = StaffClef(staff_number=1, clef=Clef.TREBLE)


def test_measure_rejects_no_voices() -> None:
    with pytest.raises(InvalidDomainValueError, match="voices"):
        Measure(
            element_id=ElementId("P1-pg1-m1"),
            index=0,
            voices=(),
            provenance=sample_provenance(),
        )


def test_measure_rejects_two_voices_with_the_same_number() -> None:
    first_voice = sample_voice("P1-pg1-m1-v1-e1")
    second_voice = sample_voice("P1-pg1-m1-v1-e2")

    with pytest.raises(InvalidDomainValueError, match="voice numbers"):
        Measure(
            element_id=ElementId("P1-pg1-m1"),
            index=0,
            voices=(first_voice, second_voice),
            provenance=sample_provenance(),
        )


def test_measure_rejects_two_printed_clefs_on_the_same_staff() -> None:
    bass_on_staff_one = StaffClef(staff_number=1, clef=Clef.BASS)

    with pytest.raises(InvalidDomainValueError, match="printed clefs"):
        Measure(
            element_id=ElementId("P1-pg1-m1"),
            index=0,
            printed_clefs=(TREBLE_ON_STAFF_ONE, bass_on_staff_one),
            voices=(sample_voice("P1-pg1-m1-v1-e1"),),
            provenance=sample_provenance(),
        )

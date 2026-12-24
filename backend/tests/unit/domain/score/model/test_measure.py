import pytest

from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.signatures import (
    Clef,
    StaffClef,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from tests.unit.domain.sample_elements import sample_provenance, sample_voice

TREBLE_ON_STAFF_ONE = StaffClef(staff_number=1, clef=Clef.TREBLE)


def test_voice_is_on_first_staff_by_default() -> None:
    voice = Voice(voice_number=1, events=())

    assert voice.staff_number == 1


def test_voice_rejects_voice_number_below_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="voice_number"):
        Voice(voice_number=0, events=())


def test_voice_rejects_staff_number_below_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="staff_number"):
        Voice(voice_number=1, staff_number=0, events=())


def test_measure_stores_no_signatures_unless_printed() -> None:
    measure = Measure(
        element_id=ElementId("P1-pg1-m1"),
        index=0,
        voices=(sample_voice("P1-pg1-m1-v1-e1"),),
        provenance=sample_provenance(),
    )

    assert measure.printed_time_signature is None
    assert measure.printed_key_signature is None
    assert measure.printed_clefs == ()
    assert measure.printed_number is None


def test_measure_rejects_negative_index() -> None:
    with pytest.raises(InvalidDomainValueError, match="index"):
        Measure(
            element_id=ElementId("P1-pg1-m1"),
            index=-1,
            voices=(sample_voice("P1-pg1-m1-v1-e1"),),
            provenance=sample_provenance(),
        )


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


def test_measure_rejects_malformed_element_id() -> None:
    with pytest.raises(InvalidDomainValueError, match="element id"):
        Measure(
            element_id=ElementId("P1.pg1.m1"),
            index=0,
            voices=(sample_voice("P1-pg1-m1-v1-e1"),),
            provenance=sample_provenance(),
        )

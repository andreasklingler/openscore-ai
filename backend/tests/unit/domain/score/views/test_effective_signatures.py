from dataclasses import replace

from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.signatures import (
    Clef,
    KeySignature,
    StaffClef,
    TimeSignature,
)
from app.domain.score.model.measure import (
    Measure,
)
from app.domain.score.model.score import (
    Part,
)
from app.domain.score.views.effective_signatures import (
    EffectiveSignatures,
    effective_signatures,
)
from tests.unit.domain.sample_elements import sample_measure

THREE_FOUR = TimeSignature(beats=3, beat_unit=4)
FOUR_FOUR = TimeSignature(beats=4, beat_unit=4)
D_MAJOR = KeySignature(fifths=2)
TREBLE_ON_STAFF_1 = StaffClef(staff_number=1, clef=Clef.TREBLE)
BASS_ON_STAFF_1 = StaffClef(staff_number=1, clef=Clef.BASS)
BASS_ON_STAFF_2 = StaffClef(staff_number=2, clef=Clef.BASS)


def _part_of(*measures: Measure) -> Part:
    return Part(element_id=element_id_from_text("P1"), name="Melody", measures=measures)


def _plain_measure(index: int) -> Measure:
    return sample_measure(element_id=f"P1-pg1-m{index + 1}", index=index)


def test_first_measure_without_printed_signs_has_nothing_in_force() -> None:
    part = _part_of(_plain_measure(0))

    signatures = effective_signatures(part)

    expected = EffectiveSignatures(
        measure_index=0, time_signature=None, key_signature=None, clefs=()
    )
    assert signatures == (expected,)


def test_printed_signs_are_carried_forward_to_later_measures() -> None:
    first_measure = replace(
        _plain_measure(0),
        printed_time_signature=THREE_FOUR,
        printed_key_signature=D_MAJOR,
        printed_clefs=(TREBLE_ON_STAFF_1,),
    )
    part = _part_of(first_measure, _plain_measure(1))

    signatures = effective_signatures(part)

    expected_second = EffectiveSignatures(
        measure_index=1,
        time_signature=THREE_FOUR,
        key_signature=D_MAJOR,
        clefs=(TREBLE_ON_STAFF_1,),
    )
    assert signatures[1] == expected_second


def test_printed_time_signature_replaces_the_one_in_force() -> None:
    first_measure = replace(_plain_measure(0), printed_time_signature=THREE_FOUR)
    second_measure = replace(_plain_measure(1), printed_time_signature=FOUR_FOUR)
    part = _part_of(first_measure, second_measure, _plain_measure(2))

    signatures = effective_signatures(part)

    assert signatures[2].time_signature == FOUR_FOUR


def test_key_signature_stays_none_until_first_printed() -> None:
    second_measure = replace(_plain_measure(1), printed_key_signature=D_MAJOR)
    part = _part_of(_plain_measure(0), second_measure)

    signatures = effective_signatures(part)

    assert (signatures[0].key_signature, signatures[1].key_signature) == (None, D_MAJOR)


def test_printed_clef_replaces_only_its_own_staff() -> None:
    first_measure = replace(_plain_measure(0), printed_clefs=(TREBLE_ON_STAFF_1, BASS_ON_STAFF_2))
    second_measure = replace(_plain_measure(1), printed_clefs=(BASS_ON_STAFF_1,))
    part = _part_of(first_measure, second_measure)

    signatures = effective_signatures(part)

    assert signatures[1].clefs == (BASS_ON_STAFF_1, BASS_ON_STAFF_2)


def test_clefs_are_ordered_by_staff_number() -> None:
    first_measure = replace(_plain_measure(0), printed_clefs=(BASS_ON_STAFF_2,))
    second_measure = replace(_plain_measure(1), printed_clefs=(TREBLE_ON_STAFF_1,))
    part = _part_of(first_measure, second_measure)

    signatures = effective_signatures(part)

    assert signatures[1].clefs == (TREBLE_ON_STAFF_1, BASS_ON_STAFF_2)


def test_clef_on_staff_returns_the_clef_in_force() -> None:
    signatures = EffectiveSignatures(
        measure_index=0,
        time_signature=None,
        key_signature=None,
        clefs=(TREBLE_ON_STAFF_1, BASS_ON_STAFF_2),
    )

    assert signatures.clef_on_staff(2) == Clef.BASS


def test_clef_on_staff_without_printed_clef_is_none() -> None:
    signatures = EffectiveSignatures(
        measure_index=0, time_signature=None, key_signature=None, clefs=(TREBLE_ON_STAFF_1,)
    )

    assert signatures.clef_on_staff(2) is None

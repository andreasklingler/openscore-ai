from app.domain.score.signatures import Clef, KeySignature, StaffClef, TimeSignature
from app.domain.score.views.effective_signatures import EffectiveSignatures
from app.exporters.signatures_for_export import (
    DEFAULT_CLEF,
    DEFAULT_KEY_SIGNATURE,
    DEFAULT_TIME_SIGNATURE,
    signatures_for_export,
)


def test_defaults_fill_in_signatures_not_printed_yet() -> None:
    nothing_printed = EffectiveSignatures(
        measure_index=0, time_signature=None, key_signature=None, clefs=()
    )

    signatures = signatures_for_export(nothing_printed)

    assert (
        signatures.time_signature == DEFAULT_TIME_SIGNATURE == TimeSignature(beats=4, beat_unit=4)
    )
    assert signatures.key_signature == DEFAULT_KEY_SIGNATURE == KeySignature(fifths=0)
    assert signatures.clef == DEFAULT_CLEF == Clef.TREBLE


def test_signatures_in_force_are_kept() -> None:
    three_four = TimeSignature(beats=3, beat_unit=4)
    d_major = KeySignature(fifths=2)
    bass_clef = StaffClef(staff_number=1, clef=Clef.BASS)
    in_force = EffectiveSignatures(
        measure_index=4, time_signature=three_four, key_signature=d_major, clefs=(bass_clef,)
    )

    signatures = signatures_for_export(in_force)

    assert signatures.time_signature == three_four
    assert signatures.key_signature == d_major
    assert signatures.clef == Clef.BASS


def test_clef_of_another_staff_does_not_count_for_the_exported_staff() -> None:
    clef_on_second_staff = StaffClef(staff_number=2, clef=Clef.BASS)
    in_force = EffectiveSignatures(
        measure_index=0, time_signature=None, key_signature=None, clefs=(clef_on_second_staff,)
    )

    signatures = signatures_for_export(in_force)

    assert signatures.clef == DEFAULT_CLEF

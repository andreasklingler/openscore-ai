from app.domain.score.basics.signatures import (
    Clef,
    KeySignature,
    StaffClef,
    TimeSignature,
)
from app.domain.score.views.effective_signatures import (
    EffectiveSignatures,
)
from app.exporters.sound.signatures_for_export import (
    DEFAULT_CLEF,
    DEFAULT_KEY_SIGNATURE,
    DEFAULT_TIME_SIGNATURE,
    SignaturesForExport,
    signature_changes,
    signatures_for_export,
)

F_MAJOR = KeySignature(fifths=-1)
FOUR_FOUR = TimeSignature(beats=4, beat_unit=4)
TREBLE_IN_F_MAJOR = SignaturesForExport(
    time_signature=FOUR_FOUR, key_signature=F_MAJOR, clef=Clef.TREBLE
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


def test_lower_staff_without_a_printed_clef_gets_bass_clef() -> None:
    nothing_printed = EffectiveSignatures(
        measure_index=0, time_signature=None, key_signature=None, clefs=()
    )

    signatures = signatures_for_export(nothing_printed, staff_number=2)

    assert signatures.clef == Clef.BASS


def test_each_staff_gets_its_own_clef() -> None:
    clefs = (
        StaffClef(staff_number=1, clef=Clef.BASS),
        StaffClef(staff_number=2, clef=Clef.TREBLE),
    )
    in_force = EffectiveSignatures(
        measure_index=0, time_signature=None, key_signature=None, clefs=clefs
    )

    assert signatures_for_export(in_force, staff_number=1).clef == Clef.BASS
    assert signatures_for_export(in_force, staff_number=2).clef == Clef.TREBLE


def test_first_measure_writes_every_signature() -> None:
    changes = signature_changes(signatures=TREBLE_IN_F_MAJOR, signatures_before=None)

    assert changes.time_signature == FOUR_FOUR
    assert changes.key_signature == F_MAJOR
    assert changes.clef == Clef.TREBLE


def test_signatures_repeated_unchanged_are_not_written_again() -> None:
    changes = signature_changes(signatures=TREBLE_IN_F_MAJOR, signatures_before=TREBLE_IN_F_MAJOR)

    assert changes.time_signature is None
    assert changes.key_signature is None
    assert changes.clef is None


def test_only_the_signatures_that_change_are_written() -> None:
    three_four = TimeSignature(beats=3, beat_unit=4)
    new_time_and_clef = SignaturesForExport(
        time_signature=three_four, key_signature=F_MAJOR, clef=Clef.BASS
    )

    changes = signature_changes(signatures=new_time_and_clef, signatures_before=TREBLE_IN_F_MAJOR)

    assert changes.time_signature == three_four
    assert changes.key_signature is None
    assert changes.clef == Clef.BASS

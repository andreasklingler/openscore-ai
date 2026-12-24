"""The signatures an exported measure is written with, filling in defaults where none is printed.

A file needs a clef, a key and a time signature from its first measure on, even where the sheet
shows none. The defaults are treble clef (bass clef on a part's lower staves), C major and 4/4.
After the first measure, a signature is written only where it changes: handwritten sheets repeat
the clef and key at the start of every system, and writing those repeats would show a clef and key
change at every line.
"""

from dataclasses import dataclass

from app.domain.score.basics.signatures import (
    FIRST_STAFF_NUMBER,
    Clef,
    KeySignature,
    TimeSignature,
)
from app.domain.score.views.effective_signatures import (
    EffectiveSignatures,
)

DEFAULT_TIME_SIGNATURE = TimeSignature(beats=4, beat_unit=4)
DEFAULT_KEY_SIGNATURE = KeySignature(fifths=0)
DEFAULT_CLEF = Clef.TREBLE
DEFAULT_LOWER_STAFF_CLEF = Clef.BASS
"""The default below a part's top staff: a piano or organ reads its lower staves in bass clef."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SignaturesForExport:
    """The signatures in force at a measure of one staff, with defaults where none is printed.

    Attributes:
        time_signature: The time signature in force, else 4/4.
        key_signature: The key signature in force, else C major.
        clef: The clef in force on the staff, else treble on the top staff and bass below it.
    """

    time_signature: TimeSignature
    key_signature: KeySignature
    clef: Clef


def signatures_for_export(
    signatures: EffectiveSignatures, *, staff_number: int = FIRST_STAFF_NUMBER
) -> SignaturesForExport:
    """Fill in the default for each signature that has not been printed yet.

    Args:
        signatures: The signatures in force at one measure.
        staff_number: The staff whose clef is wanted, counted from 1.

    Returns:
        The signatures to write and to time the measure with.
    """
    time_signature = signatures.time_signature
    if time_signature is None:
        time_signature = DEFAULT_TIME_SIGNATURE
    key_signature = signatures.key_signature
    if key_signature is None:
        key_signature = DEFAULT_KEY_SIGNATURE
    clef = signatures.clef_on_staff(staff_number)
    if clef is None:
        clef = DEFAULT_CLEF if staff_number == FIRST_STAFF_NUMBER else DEFAULT_LOWER_STAFF_CLEF
    return SignaturesForExport(
        time_signature=time_signature, key_signature=key_signature, clef=clef
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class SignatureChanges:
    """The signatures to write at a measure: all at a staff's first measure, later only changes.

    Attributes:
        time_signature: The new time signature, or None if it stays the same.
        key_signature: The new key signature, or None if it stays the same.
        clef: The new clef on the staff, or None if it stays the same.
    """

    time_signature: TimeSignature | None
    key_signature: KeySignature | None
    clef: Clef | None


def signature_changes(
    *, signatures: SignaturesForExport, signatures_before: SignaturesForExport | None
) -> SignatureChanges:
    """Pick the signatures a measure must write: all at the first measure, later only changes.

    Args:
        signatures: The signatures in force at the measure.
        signatures_before: The signatures in force at the measure before, or None at the first
            measure of a part.

    Returns:
        The signatures to write, None for each one that stays the same.
    """
    if signatures_before is None:
        return SignatureChanges(
            time_signature=signatures.time_signature,
            key_signature=signatures.key_signature,
            clef=signatures.clef,
        )
    time_signature_change = _changed_value(
        value=signatures.time_signature, value_before=signatures_before.time_signature
    )
    key_signature_change = _changed_value(
        value=signatures.key_signature, value_before=signatures_before.key_signature
    )
    clef_change = _changed_value(value=signatures.clef, value_before=signatures_before.clef)
    return SignatureChanges(
        time_signature=time_signature_change, key_signature=key_signature_change, clef=clef_change
    )


def _changed_value[Value](*, value: Value, value_before: Value) -> Value | None:
    if value == value_before:
        return None
    return value

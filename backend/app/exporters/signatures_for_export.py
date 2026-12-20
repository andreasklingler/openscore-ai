"""The signatures an exported measure is written with, filling in defaults where none is printed.

A file needs a clef, a key and a time signature from its first measure on, even where the sheet
shows none. The defaults are treble clef, C major and 4/4.
"""

from dataclasses import dataclass

from app.domain.score.signatures import Clef, KeySignature, TimeSignature
from app.domain.score.views.effective_signatures import EffectiveSignatures

DEFAULT_TIME_SIGNATURE = TimeSignature(beats=4, beat_unit=4)
DEFAULT_KEY_SIGNATURE = KeySignature(fifths=0)
DEFAULT_CLEF = Clef.TREBLE

EXPORTED_STAFF_NUMBER = 1
"""v1 exports one staff per part."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SignaturesForExport:
    """The signatures in force at a measure, with defaults where none has been printed yet.

    Attributes:
        time_signature: The time signature in force, else 4/4.
        key_signature: The key signature in force, else C major.
        clef: The clef in force on the exported staff, else treble.
    """

    time_signature: TimeSignature
    key_signature: KeySignature
    clef: Clef


def signatures_for_export(signatures: EffectiveSignatures) -> SignaturesForExport:
    """Fill in the default for each signature that has not been printed yet.

    Args:
        signatures: The signatures in force at one measure.

    Returns:
        The signatures to write and to time the measure with.
    """
    time_signature = signatures.time_signature
    if time_signature is None:
        time_signature = DEFAULT_TIME_SIGNATURE
    key_signature = signatures.key_signature
    if key_signature is None:
        key_signature = DEFAULT_KEY_SIGNATURE
    clef = signatures.clef_on_staff(EXPORTED_STAFF_NUMBER)
    if clef is None:
        clef = DEFAULT_CLEF
    return SignaturesForExport(
        time_signature=time_signature, key_signature=key_signature, clef=clef
    )

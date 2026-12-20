"""Measures and the voices inside them."""

from dataclasses import dataclass

from app.domain.score.element_id import ElementId
from app.domain.score.events import Event
from app.domain.score.provenance import Provenance
from app.domain.score.signatures import KeySignature, StaffClef, TimeSignature
from app.domain.validation import require_at_least, require_not_empty, require_unique

FIRST_VOICE_NUMBER = 1
FIRST_STAFF_NUMBER = 1
FIRST_MEASURE_INDEX = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class Voice:
    """One line of events inside one measure.

    A voice line across measures is all voices of one part with the same `voice_number`.

    Attributes:
        voice_number: The voice line this voice belongs to, counted from 1.
        staff_number: The staff the voice is written on, counted from 1.
        events: The notes and rests in time order. Empty if nothing was read.
    """

    voice_number: int
    staff_number: int = FIRST_STAFF_NUMBER
    events: tuple[Event, ...]

    def __post_init__(self) -> None:
        """Check that voice and staff numbers are counted from 1."""
        require_at_least(
            field_name="voice_number", value=self.voice_number, minimum=FIRST_VOICE_NUMBER
        )
        require_at_least(
            field_name="staff_number", value=self.staff_number, minimum=FIRST_STAFF_NUMBER
        )


def check_measure_voices_and_clefs(
    *, voices: tuple[Voice, ...], printed_clefs: tuple[StaffClef, ...]
) -> None:
    """Check the invariants that `Measure` and `PageMeasure` share.

    Args:
        voices: The voices of the measure: at least one, with distinct voice numbers.
        printed_clefs: The printed clefs of the measure: at most one per staff.

    Raises:
        InvalidDomainValueError: If an invariant is broken.
    """
    require_not_empty(field_name="voices", values=voices)
    voice_numbers = [voice.voice_number for voice in voices]
    require_unique(field_name="voice numbers", values=voice_numbers)
    clef_staff_numbers = [staff_clef.staff_number for staff_clef in printed_clefs]
    require_unique(field_name="staff numbers of printed clefs", values=clef_staff_numbers)


@dataclass(frozen=True, slots=True, kw_only=True)
class Measure:
    """One measure of a part, placed in the score.

    Signatures are stored only where they are printed in this measure. The signature in force
    at a measure is a derived view, so what the sheet says stays apart from what we infer.

    Attributes:
        element_id: Stable id, unique within the score, e.g. `P1-pg3-m2`.
        index: Running position in the part, from 0, the same across all parts. Positions in
            time always use the index.
        printed_number: The measure number printed on the sheet, if any (sheets print `12a`).
        printed_time_signature: The time signature printed in this measure, if any.
        printed_key_signature: The key signature printed in this measure, if any.
        printed_clefs: The clefs printed in this measure, at most one per staff.
        voices: The voices of this measure, at least one.
        provenance: Where the measure was read and how sure the AI was.
    """

    element_id: ElementId
    index: int
    printed_number: str | None = None
    printed_time_signature: TimeSignature | None = None
    printed_key_signature: KeySignature | None = None
    printed_clefs: tuple[StaffClef, ...] = ()
    voices: tuple[Voice, ...]
    provenance: Provenance

    def __post_init__(self) -> None:
        """Check the index, the voices and the printed clefs."""
        require_at_least(field_name="index", value=self.index, minimum=FIRST_MEASURE_INDEX)
        check_measure_voices_and_clefs(voices=self.voices, printed_clefs=self.printed_clefs)

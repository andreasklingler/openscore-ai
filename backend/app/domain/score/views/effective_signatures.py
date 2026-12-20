"""The time signature, key signature and clefs in force at each measure of a part.

A measure stores only the signs printed in it. What is in force is carried forward from the
last printed sign, so it is derived here instead of being stored twice.
"""

from dataclasses import dataclass

from app.domain.score.measure import Measure
from app.domain.score.score import Part
from app.domain.score.signatures import Clef, KeySignature, StaffClef, TimeSignature


@dataclass(frozen=True, slots=True, kw_only=True)
class EffectiveSignatures:
    """The signs in force at one measure.

    Attributes:
        measure_index: The measure these signs apply to.
        time_signature: The time signature in force, `None` while none has been printed.
        key_signature: The key signature in force, `None` while none has been printed.
        clefs: The clef in force on each staff that has had one printed, ordered by staff
            number. A staff without a printed clef yet is missing.
    """

    measure_index: int
    time_signature: TimeSignature | None
    key_signature: KeySignature | None
    clefs: tuple[StaffClef, ...]

    def clef_on_staff(self, staff_number: int) -> Clef | None:
        """Return the clef in force on one staff.

        Args:
            staff_number: The staff within the part, counted from 1.

        Returns:
            The clef, or `None` while no clef has been printed on that staff.
        """
        for staff_clef in self.clefs:
            if staff_clef.staff_number == staff_number:
                return staff_clef.clef
        return None


def effective_signatures(part: Part) -> tuple[EffectiveSignatures, ...]:
    """Return the signs in force at every measure of a part.

    Args:
        part: The part to read.

    Returns:
        One entry per measure, in measure order, so entry `i` belongs to measure index `i`.
    """
    signatures_per_measure: list[EffectiveSignatures] = []
    signatures_before: EffectiveSignatures | None = None
    for measure in part.measures:
        signatures_in_force = _signatures_in_force_at_measure(
            signatures_before=signatures_before, measure=measure
        )
        signatures_per_measure.append(signatures_in_force)
        signatures_before = signatures_in_force
    return tuple(signatures_per_measure)


def _signatures_in_force_at_measure(
    *, signatures_before: EffectiveSignatures | None, measure: Measure
) -> EffectiveSignatures:
    """Apply the signs printed in `measure` on top of those in force before it.

    `signatures_before` is `None` for the first measure, where nothing is in force yet.
    """
    if signatures_before is None:
        return EffectiveSignatures(
            measure_index=measure.index,
            time_signature=measure.printed_time_signature,
            key_signature=measure.printed_key_signature,
            clefs=_clefs_after_printed_clefs(clefs_before=(), printed_clefs=measure.printed_clefs),
        )
    time_signature = signatures_before.time_signature
    if measure.printed_time_signature is not None:
        time_signature = measure.printed_time_signature
    key_signature = signatures_before.key_signature
    if measure.printed_key_signature is not None:
        key_signature = measure.printed_key_signature
    clefs = _clefs_after_printed_clefs(
        clefs_before=signatures_before.clefs, printed_clefs=measure.printed_clefs
    )
    return EffectiveSignatures(
        measure_index=measure.index,
        time_signature=time_signature,
        key_signature=key_signature,
        clefs=clefs,
    )


def _clefs_after_printed_clefs(
    *, clefs_before: tuple[StaffClef, ...], printed_clefs: tuple[StaffClef, ...]
) -> tuple[StaffClef, ...]:
    """Replace the clef of each staff that has a printed clef, keep the others."""
    clef_by_staff_number = {staff_clef.staff_number: staff_clef for staff_clef in clefs_before}
    for printed_clef in printed_clefs:
        clef_by_staff_number[printed_clef.staff_number] = printed_clef
    staff_numbers_in_order = sorted(clef_by_staff_number)
    return tuple(clef_by_staff_number[staff_number] for staff_number in staff_numbers_in_order)

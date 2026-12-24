"""The time signature, key signature and clefs in force at each measure of a part.

A measure stores only the signs printed in it. What is in force is carried forward from the
last printed sign, so it is derived here instead of being stored twice. A clef change inside a
measure counts from the next measure on: the entry of its own measure holds the clef at its start.
"""

from dataclasses import dataclass, replace

from app.domain.score.basics.signatures import (
    Clef,
    KeySignature,
    StaffClef,
    TimeSignature,
)
from app.domain.score.marks.directions import (
    ClefChange,
)
from app.domain.score.model.measure import (
    Measure,
)
from app.domain.score.model.score import (
    Part,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class EffectiveSignatures:
    """The signs in force at one measure.

    Attributes:
        measure_index: The measure these signs apply to.
        time_signature: The time signature in force, `None` while none has been printed.
        key_signature: The key signature in force, `None` while none has been printed.
        clefs: The clef in force at the start of the measure on each staff that has had one
            printed, ordered by staff number. A staff without a printed clef yet is missing.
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
    time_signature: TimeSignature | None = None
    key_signature: KeySignature | None = None
    clefs: tuple[StaffClef, ...] = ()
    for measure in part.measures:
        if measure.printed_time_signature is not None:
            time_signature = measure.printed_time_signature
        if measure.printed_key_signature is not None:
            key_signature = measure.printed_key_signature
        clefs = _clefs_after_printed_clefs(clefs_before=clefs, printed_clefs=measure.printed_clefs)
        signatures_in_force = EffectiveSignatures(
            measure_index=measure.index,
            time_signature=time_signature,
            key_signature=key_signature,
            clefs=clefs,
        )
        signatures_per_measure.append(signatures_in_force)
        clefs = signatures_after_measure(signatures=signatures_in_force, measure=measure).clefs
    return tuple(signatures_per_measure)


def signatures_after_measure(
    *, signatures: EffectiveSignatures, measure: Measure
) -> EffectiveSignatures:
    """Return the signs in force where a measure ends, after its clef changes.

    Args:
        signatures: The signs in force at the start of the measure.
        measure: That measure.
    """
    clefs = _clefs_after_printed_clefs(
        clefs_before=signatures.clefs, printed_clefs=_clefs_changed_within(measure)
    )
    return replace(signatures, clefs=clefs)


def _clefs_changed_within(measure: Measure) -> tuple[StaffClef, ...]:
    """The clefs changed to inside a measure, in time order, so the last one wins."""
    clef_changes = [
        direction for direction in measure.directions if isinstance(direction, ClefChange)
    ]
    clef_changes.sort(key=lambda clef_change: clef_change.place.offset)
    return tuple(
        StaffClef(staff_number=clef_change.place.staff_number, clef=clef_change.clef)
        for clef_change in clef_changes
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

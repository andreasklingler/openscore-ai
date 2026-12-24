from dataclasses import replace

from app.domain.review.rule_checks.basics.check_context import (
    build_check_context,
)
from app.domain.review.rule_checks.basics.settings import (
    RuleCheckSettings,
)
from app.domain.review.rule_checks.pitch.note_alignment import (
    check_note_alignment,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.provenance import (
    BoundingBox,
    ProvenanceOrigin,
)
from app.domain.score.model.events import (
    Note,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from tests.unit.domain.review.rule_checks.score_builders import full_measure, quarter_note

TOLERANCE = 0.02


def _note_at(*, element_id: str, x0: float, system_number: int | None = 1) -> Note:
    note = quarter_note(element_id)
    provenance = replace(
        note.provenance,
        bounding_box=BoundingBox(x0=x0, y0=0.1, x1=x0 + 0.01, y1=0.2),
        system_number=system_number,
    )
    return replace(note, provenance=provenance)


def _part(*, part_id: str, x_positions: tuple[float, ...]) -> Part:
    measure_id = f"{part_id}-pg1-m1"
    notes = tuple(
        _note_at(element_id=f"{measure_id}-v1-e{number}", x0=x0)
        for number, x0 in enumerate(x_positions, start=1)
    )
    measure = replace(
        full_measure(0),
        element_id=ElementId(measure_id),
        voices=(Voice(voice_number=1, events=notes),),
    )
    return Part(element_id=ElementId(part_id), name=part_id, measures=(measure,))


def _targets(*, parts: tuple[Part, ...], tolerance: float | None) -> list[str | None]:
    context = build_check_context(
        score=Score(parts=parts),
        settings=RuleCheckSettings(alignment_tolerance=tolerance),
        failed_page_numbers=frozenset(),
    )
    return [issue.target_id for issue in check_note_alignment(context)]


STRAIGHT = _part(part_id="P1", x_positions=(0.1, 0.3, 0.5, 0.7))
SHIFTED = _part(part_id="P2", x_positions=(0.1, 0.4, 0.5, 0.7))


def test_notes_printed_under_each_other_raise_nothing() -> None:
    lower = _part(part_id="P2", x_positions=(0.11, 0.3, 0.5, 0.7))

    assert _targets(parts=(STRAIGHT, lower), tolerance=TOLERANCE) == []


def test_a_note_printed_to_the_side_flags_one_measure_of_the_system() -> None:
    targets = _targets(parts=(STRAIGHT, SHIFTED), tolerance=TOLERANCE)

    assert targets == ["P1-pg1-m1"]


def test_without_a_tolerance_the_check_is_off() -> None:
    assert _targets(parts=(STRAIGHT, SHIFTED), tolerance=None) == []


def test_notes_without_a_system_and_padded_notes_are_left_out() -> None:
    notes = (
        _note_at(element_id="P2-pg1-m1-v1-e1", x0=0.9, system_number=None),
        replace(
            _note_at(element_id="P2-pg1-m1-v1-e2", x0=0.9),
            provenance=replace(
                _note_at(element_id="P2-pg1-m1-v1-e2", x0=0.9).provenance,
                origin=ProvenanceOrigin.PADDED,
            ),
        ),
    )
    measure: Measure = replace(SHIFTED.measures[0], voices=(Voice(voice_number=1, events=notes),))

    lower = replace(SHIFTED, measures=(measure,))

    assert _targets(parts=(STRAIGHT, lower), tolerance=TOLERANCE) == []


def _with_second_voice(*, part: Part, x0: float, staff_number: int) -> Part:
    note = _note_at(element_id=f"{part.element_id}-pg1-m1-v2-e1", x0=x0)
    voice = Voice(voice_number=2, staff_number=staff_number, events=(note,))
    measure = part.measures[0]
    return replace(part, measures=(replace(measure, voices=(*measure.voices, voice)),))


def test_heads_set_aside_on_one_staff_raise_nothing() -> None:
    upper = _with_second_voice(part=STRAIGHT, x0=0.125, staff_number=1)
    lower = _part(part_id="P2", x_positions=(0.1, 0.3, 0.5, 0.7))

    assert _targets(parts=(upper, lower), tolerance=TOLERANCE) == []


def test_the_two_staves_of_one_part_are_compared() -> None:
    keyboard = _with_second_voice(part=STRAIGHT, x0=0.2, staff_number=2)

    assert _targets(parts=(keyboard,), tolerance=TOLERANCE) == ["P1-pg1-m1"]


def test_the_parts_of_a_split_staff_count_as_one_staff() -> None:
    upper = replace(STRAIGHT, shares_staff_with=ElementId("P2"))
    lower = replace(SHIFTED, shares_staff_with=ElementId("P1"))

    assert _targets(parts=(upper, lower), tolerance=TOLERANCE) == []

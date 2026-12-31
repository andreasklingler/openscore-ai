"""Where a page can be turned."""

from app.domain.score.derived.calm_turns import measure_ids_of_calm_turns
from tests.unit.exporters.score_builders import (
    C4,
    full_measure_rest_of,
    measure_of,
    note_of,
    score_of,
)


def test_a_page_may_start_after_a_rest_or_with_one() -> None:
    notes = [(note_of(element_id=f"n{index}", pitch=C4),) for index in range(4)]
    score = score_of(
        (
            measure_of(index=0, events=notes[0]),
            measure_of(index=1, events=notes[1]),
            measure_of(index=2, events=(full_measure_rest_of("r2"),)),
            measure_of(index=3, events=notes[3]),
        )
    )

    calm_ids = measure_ids_of_calm_turns(score)

    measures = score.parts[0].measures
    assert calm_ids == {measures[2].element_id, measures[3].element_id}

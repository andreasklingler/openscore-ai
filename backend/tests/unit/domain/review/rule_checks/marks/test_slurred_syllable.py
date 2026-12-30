import pytest

from app.domain.review.rule_checks.marks.slurred_syllable import check_slurred_syllable
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.marks.spanners import Spanner, SpannerKind
from tests.unit.domain.review.rule_checks.marks.sung_scores import context_of_sung_bar

SLUR_OVER_TWO_NOTES = Spanner(
    kind=SpannerKind.SLUR,
    start_element_id=element_id_from_text("P1-pg1-m1-v1-e1"),
    end_element_id=element_id_from_text("P1-pg1-m1-v1-e2"),
)


@pytest.mark.parametrize(
    ("syllables", "found"),
    [(("Herr", "", "Gott"), []), (("Herr", "Gott", ""), ["P1-pg1-m1-v1-e2"])],
)
def test_a_syllable_inside_a_slur_is_reported(syllables: tuple[str, ...], found: list[str]) -> None:
    context = context_of_sung_bar(*syllables, spanners=(SLUR_OVER_TWO_NOTES,))

    issues = check_slurred_syllable(context)

    assert [issue.target_id for issue in issues] == found

import pytest

from app.domain.review.handling.score_replacement import StaleEditError
from app.domain.review.handling.sign_changes import score_with_sign
from app.domain.review.model.edits.sign_edit_types import SetSpanner
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.marks.spanners import SpannerKind
from tests.support.sample_scores import score_with_a_tie_into_a_rest


def test_a_slur_to_a_note_that_is_gone_no_longer_fits_the_score() -> None:
    edit = SetSpanner(
        element_id=element_id_from_text("P1-pg1-m1-v1-e1"),
        kind=SpannerKind.SLUR,
        end_element_id=element_id_from_text("P1-pg1-m1-v1-e9"),
    )

    with pytest.raises(StaleEditError):
        score_with_sign(score=score_with_a_tie_into_a_rest(), edit=edit)

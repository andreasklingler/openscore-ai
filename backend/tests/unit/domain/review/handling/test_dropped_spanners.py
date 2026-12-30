from dataclasses import replace

from app.domain.review.handling.dropped_spanners import (
    UndoneCorrection,
    score_with_dropped_spanners,
)
from app.domain.score.basics.element_id import element_id_from_text, voice_id_of_bar
from app.domain.score.marks.spanners import Spanner, SpannerKind
from tests.support.sample_scores import score_with_a_tie_into_a_rest


def test_a_slur_whose_other_end_is_gone_for_good_stays_away() -> None:
    score = score_with_a_tie_into_a_rest()
    part = score.parts[0]
    first_bar = part.measures[0]
    slur = Spanner(
        kind=SpannerKind.SLUR,
        start_element_id=element_id_from_text("P1-pg1-m1-v1-e1"),
        end_element_id=element_id_from_text("P1-pg1-m1-v1-e2"),
    )
    score_before = replace(score, parts=(replace(part, spanners=(slur,)),))
    voice = first_bar.voices[0]
    shortened = replace(first_bar, voices=(replace(voice, events=voice.events[:1]),))
    current = replace(score, parts=(replace(part, measures=(shortened, *part.measures[1:])),))

    undone = UndoneCorrection(
        score_before=score_before,
        score_after=current,
        voice_ids=frozenset({voice_id_of_bar(measure_id=first_bar.element_id, voice_number=1)}),
    )

    restored = score_with_dropped_spanners(score=current, undone=undone)

    assert restored.parts[0].spanners == ()

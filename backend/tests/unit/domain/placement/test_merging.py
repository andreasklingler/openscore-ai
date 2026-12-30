from dataclasses import replace
from fractions import Fraction

import pytest

from app.domain.placement.merging import (
    MergePlacementError,
    MergeRequest,
    PagePlacement,
    merged_score,
)
from app.domain.placement.removal import ScoresAroundMerge, score_without_scan
from app.domain.review.handling.score_replacement import score_with_measure_replaced
from app.domain.score.basics.element_id import ElementId, VoiceId
from app.domain.score.marks.directions import (
    DirectionPlace,
    Dynamic,
    DynamicMark,
    WordsMark,
)
from app.domain.score.marks.spanners import Spanner, SpannerKind
from app.domain.score.model.events import Event, Note
from app.domain.score.model.score import Score
from app.domain.score.model.source_scores import score_as_source
from tests.unit.domain.placement.sample_scans import Bar, score_of_parts

SCORE = score_of_parts((Bar(steps="CDE"), Bar(steps="FGA"), Bar(steps="BCD")))


def scan_of(*bars: Bar) -> Score:
    return score_as_source(score=score_of_parts(bars), source_number=2)


def request_for(
    *placements: PagePlacement, scan: Score, locked: frozenset[VoiceId] = frozenset()
) -> MergeRequest:
    return MergeRequest(
        scan_score=scan, placements=placements, job_page_count=1, corrected_voice_ids=locked
    )


def steps_of(score: Score) -> list[str]:
    return ["".join(map(_step_of, measure.voices[0].events)) for measure in score.parts[0].measures]


def _step_of(event: Event) -> str:
    assert isinstance(event, Note)
    return event.pitch.step.value


def test_a_better_version_replaces_the_notes_and_keeps_the_bar() -> None:
    scan = scan_of(Bar(steps="GGG"))
    placement = PagePlacement(page_number=1, first_bar_index=1, replaced_bar_count=1)

    merged = merged_score(score=SCORE, request=request_for(placement, scan=scan))

    assert steps_of(merged) == ["CDE", "GGG", "BCD"]
    replaced = merged.parts[0].measures[1]
    assert replaced.element_id == "P1-pg1-m2"
    assert replaced.provenance.page_number == 2
    first_note = replaced.voices[0].events[0]
    assert isinstance(first_note, Note)
    assert first_note.element_id == "P1-pg1-m2-v1-e2001"


def test_further_bars_are_added_between_bars() -> None:
    scan = scan_of(Bar(steps="EEE"), Bar(steps="AAA"))
    placement = PagePlacement(page_number=1, first_bar_index=1, replaced_bar_count=0)

    merged = merged_score(score=SCORE, request=request_for(placement, scan=scan))

    assert steps_of(merged) == ["CDE", "EEE", "AAA", "FGA", "BCD"]
    assert [measure.index for measure in merged.parts[0].measures] == [0, 1, 2, 3, 4]


def test_a_voice_the_user_corrected_keeps_its_notes() -> None:
    scan = scan_of(Bar(steps="GGG"), Bar(steps="AAA"))
    placement = PagePlacement(page_number=1, first_bar_index=0, replaced_bar_count=2)
    locked = frozenset({VoiceId("P1-pg1-m1-v1")})

    merged = merged_score(score=SCORE, request=request_for(placement, scan=scan, locked=locked))

    assert steps_of(merged) == ["CDE", "AAA", "BCD"]


def test_a_place_outside_the_score_is_refused() -> None:
    placement = PagePlacement(page_number=1, first_bar_index=2, replaced_bar_count=2)
    request = request_for(placement, scan=scan_of(Bar(steps="GGG")))

    with pytest.raises(MergePlacementError):
        merged_score(score=SCORE, request=request)


def test_removing_a_scan_brings_back_what_it_changed() -> None:
    scan = scan_of(Bar(steps="GGG"), Bar(steps="AAA", page_number=2))
    request = request_for(
        PagePlacement(page_number=1, first_bar_index=0, replaced_bar_count=2),
        PagePlacement(page_number=2, first_bar_index=3, replaced_bar_count=0),
        scan=scan,
    )
    merged = merged_score(score=SCORE, request=request)

    restored = score_without_scan(ScoresAroundMerge(current=merged, before=SCORE, after=merged))

    assert steps_of(merged) == ["GGG", "BCD", "AAA"]
    assert restored == SCORE


def test_removing_a_scan_keeps_what_changed_since() -> None:
    placement = PagePlacement(page_number=1, first_bar_index=1, replaced_bar_count=1)
    first_scan = scan_of(Bar(steps="GG"))
    second_scan = score_as_source(score=score_of_parts((Bar(steps="EE"),)), source_number=3)
    merged = merged_score(score=SCORE, request=request_for(placement, scan=first_scan))
    later = merged_score(score=merged, request=request_for(placement, scan=second_scan))

    restored = score_without_scan(ScoresAroundMerge(current=later, before=SCORE, after=merged))

    assert steps_of(restored) == ["CDE", "EE", "BCD"]


def test_a_bar_the_better_version_does_not_have_goes_and_comes_back() -> None:
    placement = PagePlacement(page_number=1, first_bar_index=0, replaced_bar_count=2)
    merged = merged_score(
        score=SCORE, request=request_for(placement, scan=scan_of(Bar(steps="GG")))
    )

    restored = score_without_scan(ScoresAroundMerge(current=merged, before=SCORE, after=merged))

    assert steps_of(merged) == ["GG", "BCD"]
    assert restored == SCORE


def with_slur(score: Score, *, start: str, end: str) -> Score:
    slur = Spanner(
        kind=SpannerKind.SLUR,
        start_element_id=ElementId(start),
        end_element_id=ElementId(end),
    )
    return replace(score, parts=(replace(score.parts[0], spanners=(slur,)), *score.parts[1:]))


def test_a_slur_of_the_scan_comes_along() -> None:
    scan = with_slur(scan_of(Bar(steps="GG")), start="S2-P1-pg1-m1-v1-e1", end="S2-P1-pg1-m1-v1-e2")
    placement = PagePlacement(page_number=1, first_bar_index=0, replaced_bar_count=1)

    (slur,) = merged_score(score=SCORE, request=request_for(placement, scan=scan)).parts[0].spanners

    assert slur.start_element_id == "P1-pg1-m1-v1-e2001"


def test_a_slur_in_a_voice_the_user_corrected_is_left_out() -> None:
    scan = with_slur(scan_of(Bar(steps="GG")), start="S2-P1-pg1-m1-v1-e1", end="S2-P1-pg1-m1-v1-e2")
    placement = PagePlacement(page_number=1, first_bar_index=0, replaced_bar_count=1)
    locked = frozenset({VoiceId("P1-pg1-m1-v1")})

    merged = merged_score(score=SCORE, request=request_for(placement, scan=scan, locked=locked))

    assert merged.parts[0].spanners == ()


def test_words_and_dynamics_stay_in_a_replaced_bar() -> None:
    place = DirectionPlace(offset=Fraction(0), staff_number=1)
    directions = (WordsMark(place=place, text="rit."), DynamicMark(place=place, dynamic=Dynamic.P))
    measure = replace(SCORE.parts[0].measures[0], directions=directions)
    score = score_with_measure_replaced(score=SCORE, new_measure=measure)
    placement = PagePlacement(page_number=1, first_bar_index=0, replaced_bar_count=1)
    request = request_for(placement, scan=scan_of(Bar(steps="GGG")))

    merged = merged_score(score=score, request=request)

    assert merged.parts[0].measures[0].directions == directions


def test_a_slur_on_replaced_notes_goes_with_them() -> None:
    slurred = with_slur(SCORE, start="P1-pg1-m1-v1-e1", end="P1-pg1-m1-v1-e2")
    placement = PagePlacement(page_number=1, first_bar_index=0, replaced_bar_count=1)
    request = request_for(placement, scan=scan_of(Bar(steps="GG")))

    merged = merged_score(score=slurred, request=request)

    assert merged.parts[0].spanners == ()


def test_removing_a_scan_brings_back_a_slur() -> None:
    slurred = with_slur(SCORE, start="P1-pg1-m1-v1-e1", end="P1-pg1-m1-v1-e2")
    placement = PagePlacement(page_number=1, first_bar_index=0, replaced_bar_count=1)
    request = request_for(placement, scan=scan_of(Bar(steps="GG")))
    merged = merged_score(score=slurred, request=request)

    restored = score_without_scan(ScoresAroundMerge(current=merged, before=slurred, after=merged))

    assert restored == slurred


def test_a_removed_bar_comes_back_in_order_after_a_later_scan_removed_its_neighbour() -> None:
    first = merged_score(
        score=SCORE,
        request=request_for(
            PagePlacement(page_number=1, first_bar_index=1, replaced_bar_count=2),
            scan=scan_of(Bar(steps="GG")),
        ),
    )
    second_scan = score_as_source(score=score_of_parts((Bar(steps="EE"),)), source_number=3)
    second = merged_score(
        score=first,
        request=request_for(
            PagePlacement(page_number=1, first_bar_index=0, replaced_bar_count=2),
            scan=second_scan,
        ),
    )

    restored = score_without_scan(ScoresAroundMerge(current=second, before=SCORE, after=first))

    assert steps_of(restored) == ["EE", "BCD"]


def test_an_earlier_removed_scan_stays_removed_when_a_later_one_goes_too() -> None:
    placement = PagePlacement(page_number=1, first_bar_index=1, replaced_bar_count=1)
    second_scan = score_as_source(score=score_of_parts((Bar(steps="EE"),)), source_number=3)
    first = merged_score(score=SCORE, request=request_for(placement, scan=scan_of(Bar(steps="GG"))))
    second = merged_score(score=first, request=request_for(placement, scan=second_scan))
    without_first = score_without_scan(ScoresAroundMerge(current=second, before=SCORE, after=first))
    first_without_first = score_without_scan(
        ScoresAroundMerge(current=first, before=SCORE, after=first)
    )

    restored = score_without_scan(
        ScoresAroundMerge(current=without_first, before=first_without_first, after=second)
    )

    assert restored == SCORE


def test_every_part_gets_the_added_bars() -> None:
    score = score_of_parts((Bar(steps="CDE"),), (Bar(steps="FGA"),))
    scan = score_as_source(
        score=score_of_parts((Bar(steps="GG"),), (Bar(steps="AA"),)), source_number=2
    )
    placement = PagePlacement(page_number=1, first_bar_index=1, replaced_bar_count=0)

    merged = merged_score(score=score, request=request_for(placement, scan=scan))

    assert [part.measures[1].element_id for part in merged.parts] == ["P1-pg2-m1", "P2-pg2-m1"]


@pytest.mark.parametrize(
    "placements",
    [
        (PagePlacement(page_number=1, first_bar_index=0, replaced_bar_count=-1),),
        (
            PagePlacement(page_number=1, first_bar_index=0, replaced_bar_count=1),
            PagePlacement(page_number=1, first_bar_index=2, replaced_bar_count=1),
        ),
    ],
)
def test_impossible_placements_are_refused(placements: tuple[PagePlacement, ...]) -> None:
    request = request_for(*placements, scan=scan_of(Bar(steps="GG")))

    with pytest.raises(MergePlacementError):
        merged_score(score=SCORE, request=request)


def test_a_scan_of_one_part_is_not_merged_into_two() -> None:
    score = score_of_parts((Bar(steps="CDE"),), (Bar(steps="FGA"),))
    placement = PagePlacement(page_number=1, first_bar_index=0, replaced_bar_count=1)

    with pytest.raises(MergePlacementError):
        merged_score(score=score, request=request_for(placement, scan=scan_of(Bar(steps="GG"))))


def test_a_bar_an_earlier_removal_brought_back_is_not_added_twice() -> None:
    shortening = PagePlacement(page_number=1, first_bar_index=0, replaced_bar_count=2)
    other_bar = PagePlacement(page_number=1, first_bar_index=1, replaced_bar_count=1)
    second_scan = score_as_source(score=score_of_parts((Bar(steps="EE"),)), source_number=3)
    first = merged_score(
        score=SCORE, request=request_for(shortening, scan=scan_of(Bar(steps="GG")))
    )
    second = merged_score(score=first, request=request_for(other_bar, scan=second_scan))
    without_first = score_without_scan(ScoresAroundMerge(current=second, before=SCORE, after=first))
    first_without_first = score_without_scan(
        ScoresAroundMerge(current=first, before=SCORE, after=first)
    )

    restored = score_without_scan(
        ScoresAroundMerge(current=without_first, before=first_without_first, after=second)
    )

    assert restored == SCORE

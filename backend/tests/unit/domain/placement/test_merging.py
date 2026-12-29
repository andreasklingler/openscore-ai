import pytest

from app.domain.placement.merging import (
    MergePlacementError,
    MergeRequest,
    PagePlacement,
    merged_score,
)
from app.domain.placement.removal import ScoresAroundMerge, score_without_scan
from app.domain.score.basics.element_id import VoiceId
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
        scan_score=scan, placements=placements, job_page_count=1, locked_voice_ids=locked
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

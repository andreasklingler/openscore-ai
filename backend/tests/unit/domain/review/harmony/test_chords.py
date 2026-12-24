import pytest

from app.domain.review.harmony.chords import (
    fits_a_chord,
)


@pytest.mark.parametrize(
    "pitch_classes",
    [{0}, {0, 7}, {0, 2}, {0, 4, 7}, {2, 5, 9}, {7, 11, 2, 5}, {11, 2, 5, 8}, {0, 4, 11}],
)
def test_parts_of_triads_and_seventh_chords_fit(pitch_classes: set[int]) -> None:
    assert fits_a_chord(frozenset(pitch_classes))


@pytest.mark.parametrize("pitch_classes", [{0, 1}, {11, 0}, {0, 2, 4}, {0, 4, 5, 7}])
def test_clusters_and_lone_semitones_do_not_fit(pitch_classes: set[int]) -> None:
    assert not fits_a_chord(frozenset(pitch_classes))

from app.domain.comparison.sequence_alignment import (
    AlignedPair,
    SequencePair,
    align_sequences,
    edit_distance_of_sequences,
)


def test_align_sequences_keeps_matches_and_substitutions_as_aligned_pairs() -> None:
    sequence_pair = SequencePair(transcribed=("a", "x", "c"), answer_key=("a", "b", "c"))

    alignment = align_sequences(sequence_pair)

    assert alignment.edit_distance == 1
    assert alignment.aligned_pairs == (
        AlignedPair(transcribed="a", answer_key="a"),
        AlignedPair(transcribed="x", answer_key="b"),
        AlignedPair(transcribed="c", answer_key="c"),
    )


def test_align_sequences_leaves_a_deleted_item_unaligned() -> None:
    sequence_pair = SequencePair(transcribed=("a", "c", "d"), answer_key=("a", "b", "c", "d"))

    alignment = align_sequences(sequence_pair)

    assert alignment.edit_distance == 1
    aligned_items = [(pair.transcribed, pair.answer_key) for pair in alignment.aligned_pairs]
    assert aligned_items == [("a", "a"), ("c", "c"), ("d", "d")]


def test_edit_distance_of_sequences_counts_the_cheapest_edits() -> None:
    sequence_pair = SequencePair(transcribed=(1, 3), answer_key=(1, 2, 3))

    assert edit_distance_of_sequences(sequence_pair) == 1


def test_edit_distance_of_sequences_against_nothing_is_the_length() -> None:
    sequence_pair: SequencePair[int] = SequencePair(transcribed=(), answer_key=(1, 2))

    assert edit_distance_of_sequences(sequence_pair) == 2

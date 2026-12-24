"""Compare a transcribed score with its answer key, for the evaluation of the AI reader.

Answer keys have no boxes, confidence or element ids, and a `Score` must not get fake ones, so
both sides are first turned into the small comparison types of this module. The comparison
itself is pure: parts are paired by their place in score order, voice lines within a part by
voice number; an edit distance per voice line pair, plus counts the evaluation report turns into
rates (docs/spec/modules/evaluation.md).
"""

from collections.abc import Sequence

from app.domain.comparison.compared_score import (
    ComparedEvent,
    ComparedEventKind,
    ComparedPart,
    ComparedScore,
    ComparedVoiceLine,
)
from app.domain.comparison.event_counts import EventCounts, PartComparison, ScoreComparison
from app.domain.comparison.flags import FlagCounts, FlagScore, FlagSource
from app.domain.comparison.mark_comparison import ComparedMark, count_marks
from app.domain.comparison.sequence_alignment import AlignedPair, SequencePair, align_sequences

FIRST_PART_NUMBER = 1
"""Part numbers in the comparison count from 1, in score order."""


def compare_scores(*, transcribed: ComparedScore, answer_key: ComparedScore) -> ScoreComparison:
    """Compare a transcribed score with its answer key.

    Parts are paired by their place in score order, and within a part pair voice lines by
    voice number. A part or line without a partner counts fully as insertions (only
    transcribed) or deletions (only in the answer key). Each line pair is aligned with an edit
    distance, see `app.domain.comparison.sequence_alignment`. Two events are equal when kind, pitch
    and length match.

    Args:
        transcribed: What the AI read.
        answer_key: The correct transcription.

    Returns:
        The counts per part position and summed over all parts.
    """
    part_count = max(len(transcribed.parts), len(answer_key.parts))
    part_comparisons = tuple(
        _compare_parts(
            part_number=part_index + FIRST_PART_NUMBER,
            transcribed=_part_at_or_none(parts=transcribed.parts, index=part_index),
            answer_key=_part_at_or_none(parts=answer_key.parts, index=part_index),
        )
        for part_index in range(part_count)
    )
    return ScoreComparison(
        part_comparisons=part_comparisons,
        measure_count_difference=transcribed.measure_count - answer_key.measure_count,
    )


def _part_at_or_none(*, parts: tuple[ComparedPart, ...], index: int) -> ComparedPart | None:
    if index < len(parts):
        return parts[index]
    return None


def _compare_parts(
    *, part_number: int, transcribed: ComparedPart | None, answer_key: ComparedPart | None
) -> PartComparison:
    """Compare the voice lines of one part position; a missing part has no lines."""
    voice_line_pairs = _voice_line_pairs(
        transcribed_lines=_voice_lines_or_none(transcribed),
        answer_key_lines=_voice_lines_or_none(answer_key),
    )
    alignments = [align_sequences(voice_line_pair) for voice_line_pair in voice_line_pairs]
    aligned_pairs = [pair for alignment in alignments for pair in alignment.aligned_pairs]
    aligned_note_pairs = [pair for pair in aligned_pairs if _are_both_sounding(pair)]
    event_counts = EventCounts(
        edit_distance=sum(alignment.edit_distance for alignment in alignments),
        answer_key_event_count=sum(len(pair.answer_key) for pair in voice_line_pairs),
        aligned_pair_count=len(aligned_pairs),
        equal_length_count=sum(1 for pair in aligned_pairs if _have_equal_lengths(pair)),
        aligned_note_pair_count=len(aligned_note_pairs),
        equal_pitch_count=sum(1 for pair in aligned_note_pairs if _have_equal_pitches(pair)),
    )
    flag_score = _flag_score_of_pairs(
        voice_line_pairs=voice_line_pairs, aligned_pairs=aligned_pairs
    )
    return PartComparison(
        flag_score=flag_score,
        part_number=part_number,
        transcribed_part_name=None if transcribed is None else transcribed.name,
        answer_key_part_name=None if answer_key is None else answer_key.name,
        event_counts=event_counts,
        mark_counts=count_marks(
            transcribed=_marks_or_none(transcribed), answer_key=_marks_or_none(answer_key)
        ),
    )


def _flag_score_of_pairs(
    *,
    voice_line_pairs: Sequence[SequencePair[ComparedEvent]],
    aligned_pairs: Sequence[AlignedPair[ComparedEvent]],
) -> FlagScore:
    """Count which wrong notes each kind of review check flagged."""
    read_events = tuple(event for pair in voice_line_pairs for event in pair.transcribed)
    right_events = tuple(
        pair.transcribed for pair in aligned_pairs if pair.transcribed == pair.answer_key
    )
    # The note head check only judges pitch, so a wrong length is not its miss or its hit.
    right_pitch_events = tuple(
        pair.transcribed for pair in aligned_pairs if _have_equal_heads(pair)
    )
    return FlagScore(
        all_checks=_flag_counts(
            read_events=read_events, right_events=right_events, sources=frozenset(FlagSource)
        ),
        note_head_check=_flag_counts(
            read_events=read_events,
            right_events=right_pitch_events,
            sources=frozenset({FlagSource.NOTE_HEAD_CHECK}),
        ),
        part_sheet_check=_flag_counts(
            read_events=read_events,
            right_events=right_events,
            sources=frozenset({FlagSource.PART_SHEET}),
        ),
    )


def _flag_counts(
    *,
    read_events: tuple[ComparedEvent, ...],
    right_events: tuple[ComparedEvent, ...],
    sources: frozenset[FlagSource],
) -> FlagCounts:
    """Count the read events that are wrong and that one of `sources` flags."""
    flagged_count = sum(1 for event in read_events if event.flagged_by & sources)
    flagged_right_count = sum(1 for event in right_events if event.flagged_by & sources)
    return FlagCounts(
        read_event_count=len(read_events),
        wrong_event_count=len(read_events) - len(right_events),
        flagged_event_count=flagged_count,
        flagged_wrong_event_count=flagged_count - flagged_right_count,
    )


def _have_equal_heads(aligned_pair: AlignedPair[ComparedEvent]) -> bool:
    """Whether both are of one kind and, if they sound, have the same pitch."""
    return aligned_pair.transcribed.kind == aligned_pair.answer_key.kind and _have_equal_pitches(
        aligned_pair
    )


def _marks_or_none(part: ComparedPart | None) -> tuple[ComparedMark, ...]:
    if part is None:
        return ()
    return part.marks


def _voice_lines_or_none(part: ComparedPart | None) -> tuple[ComparedVoiceLine, ...]:
    if part is None:
        return ()
    return part.voice_lines


def _voice_line_pairs(
    *,
    transcribed_lines: tuple[ComparedVoiceLine, ...],
    answer_key_lines: tuple[ComparedVoiceLine, ...],
) -> list[SequencePair[ComparedEvent]]:
    """Pair the voice lines of one part position by voice number, in voice number order.

    A side without the line gets no events.
    """
    transcribed_events_by_voice = {
        voice_line.voice_number: voice_line.events() for voice_line in transcribed_lines
    }
    answer_key_events_by_voice = {
        voice_line.voice_number: voice_line.events() for voice_line in answer_key_lines
    }
    all_voice_numbers = transcribed_events_by_voice.keys() | answer_key_events_by_voice.keys()
    return [
        SequencePair(
            transcribed=transcribed_events_by_voice.get(voice_number, ()),
            answer_key=answer_key_events_by_voice.get(voice_number, ()),
        )
        for voice_number in sorted(all_voice_numbers)
    ]


def _are_both_sounding(aligned_pair: AlignedPair[ComparedEvent]) -> bool:
    """Whether both events sound: a chord counts as notes for the pitch accuracy."""
    return (
        aligned_pair.transcribed.kind != ComparedEventKind.REST
        and aligned_pair.answer_key.kind != ComparedEventKind.REST
    )


def _have_equal_lengths(aligned_pair: AlignedPair[ComparedEvent]) -> bool:
    return aligned_pair.transcribed.length == aligned_pair.answer_key.length


def _have_equal_pitches(aligned_pair: AlignedPair[ComparedEvent]) -> bool:
    transcribed, answer_key = aligned_pair.transcribed, aligned_pair.answer_key
    return (
        transcribed.pitch == answer_key.pitch
        and transcribed.chord_pitches == answer_key.chord_pitches
    )

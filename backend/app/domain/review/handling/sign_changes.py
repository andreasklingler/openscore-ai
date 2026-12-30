"""Apply an edit of a sign that stands beside the notes, such as a dynamic, repeat sign or slur."""

from dataclasses import dataclass, replace
from itertools import chain, pairwise

from app.domain.review.handling.score_replacement import StaleEditError, score_with_measure_replaced
from app.domain.review.model.edits.sign_edit_types import (
    MarkBesideNotes,
    SetDynamic,
    SetKeySignature,
    SetRepeatSigns,
    SetSpanner,
    SetTimeSignature,
    SetWords,
)
from app.domain.score.basics.signatures import ALLOWED_FIFTHS, KeySignature, TimeSignature
from app.domain.score.instruments.transposition import written_key_offset
from app.domain.score.marks.spanners import Spanner
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Part, Score
from app.domain.score.views.direction_places import measure_with_dynamic, measure_with_words
from app.domain.score.views.effective_signatures import effective_signatures
from app.domain.score.views.playback_order import bar_index_of
from app.domain.score.views.spanners_at import chord_ids_of, part_with_element, spanner_from

PITCH_CLASSES_PER_OCTAVE = 12


def score_with_sign(*, score: Score, edit: MarkBesideNotes) -> Score:
    """Apply one edit of a sign to a new score.

    Raises:
        StaleEditError: If the bar or note the sign stands at no longer exists.
    """
    if isinstance(edit, SetTimeSignature):
        return _score_with_time_signature(score=score, edit=edit)
    if isinstance(edit, SetKeySignature):
        return _score_with_key_signature(score=score, edit=edit)
    if isinstance(edit, SetRepeatSigns):
        return _score_with_repeat_signs(score=score, edit=edit)
    if isinstance(edit, SetDynamic | SetWords):
        return _score_with_direction(score=score, edit=edit)
    return _score_with_spanner(score=score, edit=edit)


def _score_with_repeat_signs(*, score: Score, edit: SetRepeatSigns) -> Score:
    """All parts repeat together, so the same bar of every part gets the signs."""
    index = bar_index_of(score=score, measure_id=edit.measure_id)
    if index is None:
        message = f"no measure with id {edit.measure_id!r} in the score"
        raise StaleEditError(message)
    changed_score = score
    for part in score.parts:
        new_measure = replace(part.measures[index], repeat_marks=edit.repeat_marks)
        changed_score = score_with_measure_replaced(score=changed_score, new_measure=new_measure)
    return changed_score


def _score_with_time_signature(*, score: Score, edit: SetTimeSignature) -> Score:
    """All parts change their time together."""
    index = bar_index_of(score=score, measure_id=edit.measure_id)
    if index is None:
        message = f"no measure with id {edit.measure_id!r} in the score"
        raise StaleEditError(message)
    changed_score = score
    for part in score.parts:
        measure = _measure_in_the_new_time(part=part, index=index, new_time=edit.time_signature)
        changed_score = score_with_measure_replaced(score=changed_score, new_measure=measure)
    return changed_score


def _measure_in_the_new_time(*, part: Part, index: int, new_time: TimeSignature) -> Measure:
    """The bar prints the new time, unless it holds there anyway.

    It then holds up to the next time signature written in the part, which stays.
    """
    time_before = None if index == 0 else effective_signatures(part)[index - 1].time_signature
    printed_time = None if new_time == time_before else new_time
    return replace(part.measures[index], printed_time_signature=printed_time)


@dataclass(frozen=True, slots=True, kw_only=True)
class KeyRun:
    """The bars of one part a new key holds for.

    Attributes:
        measures: The bars, from the one where it starts.
        old_fifths: The sharps or flats in force there before.
        new_fifths: The sharps or flats the part writes now.
        printed_keys: What each bar prints afterwards.
    """

    measures: tuple[Measure, ...]
    old_fifths: int
    new_fifths: int
    printed_keys: tuple[KeySignature | None, ...]


def _score_with_key_signature(*, score: Score, edit: SetKeySignature) -> Score:
    changed_score = score
    for run in key_runs(score=score, edit=edit):
        for measure, printed_key in zip(run.measures, run.printed_keys, strict=True):
            new_measure = replace(measure, printed_key_signature=printed_key)
            changed_score = score_with_measure_replaced(
                score=changed_score, new_measure=new_measure
            )
    return changed_score


def key_runs(*, score: Score, edit: SetKeySignature) -> list[KeyRun]:
    """Where the new key holds in each part, transposed as the part writes it.

    Raises:
        StaleEditError: If the bar no longer exists.
    """
    index = bar_index_of(score=score, measure_id=edit.measure_id)
    own_part = part_with_element(score=score, element_id=edit.element_id)
    if index is None or own_part is None:
        message = f"no note or rest with id {edit.element_id!r} in the score"
        raise StaleEditError(message)
    own_offset = written_key_offset(own_part.transposition)
    concert_fifths = edit.key_signature.fifths - own_offset
    return [
        _key_run(
            part=part,
            index=index,
            new_key=_writable_key(concert_fifths + written_key_offset(part.transposition)),
        )
        for part in score.parts
    ]


def _writable_key(fifths: int) -> KeySignature:
    """Past seven sharps or flats, the key that sounds the same is written."""
    if fifths > ALLOWED_FIFTHS[-1]:
        return KeySignature(fifths=fifths - PITCH_CLASSES_PER_OCTAVE)
    if fifths < ALLOWED_FIFTHS[0]:
        return KeySignature(fifths=fifths + PITCH_CLASSES_PER_OCTAVE)
    return KeySignature(fifths=fifths)


def _key_run(*, part: Part, index: int, new_key: KeySignature) -> KeyRun:
    """The bar, and those after it up to the next other key written in the part."""
    signatures = effective_signatures(part)
    old_key = signatures[index].key_signature
    key_before = None if index == 0 else signatures[index - 1].key_signature
    fifths_before = 0 if key_before is None else key_before.fifths
    measures = [part.measures[index]]
    printed_keys = [None if new_key.fifths == fifths_before else new_key]
    for previous, measure in pairwise(part.measures[index:]):
        printed_key = measure.printed_key_signature
        repeats_the_old_key = printed_key == old_key and _starts_a_system(
            measure=measure, previous=previous
        )
        if printed_key is not None and not repeats_the_old_key:
            break
        measures.append(measure)
        printed_keys.append(None if printed_key is None else new_key)
    return KeyRun(
        measures=tuple(measures),
        old_fifths=0 if old_key is None else old_key.fifths,
        new_fifths=new_key.fifths,
        printed_keys=tuple(printed_keys),
    )


def _starts_a_system(*, measure: Measure, previous: Measure) -> bool:
    """A key written again at the start of a line is the same key, not a change."""
    place = (measure.provenance.page_number, measure.provenance.system_number)
    previous_place = (previous.provenance.page_number, previous.provenance.system_number)
    return place != previous_place


def _score_with_direction(*, score: Score, edit: SetDynamic | SetWords) -> Score:
    measures = chain.from_iterable(part.measures for part in score.parts)
    old_measure = next((each for each in measures if each.element_id == edit.measure_id), None)
    if old_measure is None:
        message = f"no measure with id {edit.measure_id!r} in the score"
        raise StaleEditError(message)
    new_measure = _measure_with_direction(measure=old_measure, edit=edit)
    return score_with_measure_replaced(score=score, new_measure=new_measure)


def _measure_with_direction(*, measure: Measure, edit: SetDynamic | SetWords) -> Measure:
    if isinstance(edit, SetWords):
        return measure_with_words(measure=measure, place=edit.place, words=edit.words)
    return measure_with_dynamic(measure=measure, place=edit.place, dynamic=edit.dynamic)


def _score_with_spanner(*, score: Score, edit: SetSpanner) -> Score:
    part = part_with_element(score=score, element_id=edit.element_id)
    if part is None:
        message = f"no note or rest with id {edit.element_id!r} in the score"
        raise StaleEditError(message)
    old_spanner = spanner_from(score=score, element_id=edit.element_id, kind=edit.kind)
    new_spanners = tuple(spanner for spanner in part.spanners if spanner != old_spanner)
    if edit.end_element_id is not None:
        if not chord_ids_of(part=part, element_id=edit.end_element_id):
            message = f"no note or rest with id {edit.end_element_id!r} to end the {edit.kind}"
            raise StaleEditError(message)
        added = Spanner(
            kind=edit.kind,
            start_element_id=edit.element_id,
            end_element_id=edit.end_element_id,
        )
        new_spanners = (*new_spanners, added)
    new_part = replace(part, spanners=new_spanners)
    parts = tuple(new_part if each is part else each for each in score.parts)
    return replace(score, parts=parts)

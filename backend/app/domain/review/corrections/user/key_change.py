"""A change of the key signature by the user: the printed keys, and the notes that follow it."""

from dataclasses import dataclass, replace
from itertools import chain, pairwise

from app.domain.review.corrections.user.annotation_changes import (
    ImpossibleCorrectionError,
    changed_note_error,
)
from app.domain.review.model.edits.bar_edit_types import SetPrintedKeySignature, SetVoice
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.edits.sign_edit_types import SetKeySignature
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.provenance import EventReading
from app.domain.score.basics.signatures import ALLOWED_FIFTHS, KeySignature
from app.domain.score.instruments.transposition import written_key_offset
from app.domain.score.model.key_repitch import KeyRepitch, measure_in_key
from app.domain.score.model.measure import Measure, notes_and_rests_of_measure
from app.domain.score.model.score import Part, Score
from app.domain.score.views.direction_places import direction_place_of
from app.domain.score.views.effective_signatures import effective_signatures
from app.domain.score.views.playback_order import bar_index_of
from app.domain.score.views.spanners_at import part_with_element
from app.domain.score.views.tie_chains import links_of_score, tied_with

NO_ACCIDENTALS = KeySignature(fifths=0)


@dataclass(frozen=True, slots=True, kw_only=True)
class KeySignatureChange:
    """The key signature from the bar a note or rest stands in, as its part writes it."""

    element_id: ElementId
    expected: EventReading
    expected_key_signature: KeySignature | None
    key_signature: KeySignature


@dataclass(frozen=True, slots=True, kw_only=True)
class _KeyRun:
    """The bars of one part a new key holds for.

    Attributes:
        measures: The bars as shown, from the one where it starts.
        old_key: The key in force there before.
        new_key: The key the part writes now.
        printed_keys: What each bar prints afterwards.
    """

    measures: tuple[Measure, ...]
    old_key: KeySignature | None
    new_key: KeySignature
    printed_keys: tuple[KeySignature | None, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class KeyChangeScores:
    """The scores a key change is worked out from.

    Attributes:
        shown: What the user sees.
        saved: The stored version, which may hold a page read in a wrong key.
        slip_corrected: The stored version with only such pages corrected.
    """

    shown: Score
    saved: Score
    slip_corrected: Score


def key_change_edits(
    *, scores: KeyChangeScores, change: KeySignatureChange
) -> tuple[ScoreEdit, ...]:
    """The bars whose notes follow the new key, the bars that print it, then the key itself.

    Each bar that changes has its own edit, so that a page read again later cannot move the
    change to other bars.
    What the app corrects of a wrongly read key is stored too: the change could end that
    correction. Bars with stored voices are the user's from then on.

    Raises:
        ScoreVersionConflictError: If the key changed in the meantime.
        ImpossibleCorrectionError: If every part has this key already, or a transposing part
            cannot write it.
    """
    own_bar_id = _own_bar_id(shown_score=scores.shown, change=change)
    runs = _key_runs(score=scores.shown, own_bar_id=own_bar_id, change=change)
    if all(run.new_key == (run.old_key or NO_ACCIDENTALS) for run in runs):
        message = "The bar already has this key signature."
        raise ImpossibleCorrectionError(message=message)
    changed_bars = _bars_after_change(scores=scores, runs=runs)
    voice_edits = _voice_edits(scores=scores, changed_bars=changed_bars)
    print_edits = _print_edits(
        saved_score=scores.saved, changed_bars=changed_bars, own_bar_id=own_bar_id
    )
    own_edit = SetKeySignature(
        element_id=change.element_id,
        measure_id=own_bar_id,
        key_signature=change.key_signature,
        printed_key_signature=changed_bars[own_bar_id].printed_key_signature,
    )
    return (*voice_edits, *print_edits, own_edit)


def _own_bar_id(*, shown_score: Score, change: KeySignatureChange) -> ElementId:
    """The bar of the user's note, if it still has the key the user saw."""
    found = direction_place_of(score=shown_score, element_id=change.element_id)
    part = part_with_element(score=shown_score, element_id=change.element_id)
    if found is None or part is None:
        raise changed_note_error()
    shown_key = effective_signatures(part)[found.measure.index].key_signature
    if shown_key != change.expected_key_signature:
        raise changed_note_error()
    return found.measure.element_id


def _key_runs(*, score: Score, own_bar_id: ElementId, change: KeySignatureChange) -> list[_KeyRun]:
    """Where the new key holds in each part, transposed as the part writes it."""
    index = bar_index_of(score=score, measure_id=own_bar_id)
    own_part = part_with_element(score=score, element_id=change.element_id)
    if index is None or own_part is None:
        raise changed_note_error()
    own_offset = written_key_offset(own_part.transposition)
    concert_fifths = change.key_signature.fifths - own_offset
    return [
        _key_run(
            part=part,
            index=index,
            new_key=_writable_key(concert_fifths + written_key_offset(part.transposition)),
        )
        for part in score.parts
    ]


def _writable_key(fifths: int) -> KeySignature:
    if fifths not in ALLOWED_FIFTHS:
        message = "A transposing part cannot write this key: it needs more than seven signs."
        raise ImpossibleCorrectionError(message=message)
    return KeySignature(fifths=fifths)


def _key_run(*, part: Part, index: int, new_key: KeySignature) -> _KeyRun:
    """The bar, and those after it up to the next other key written in the part."""
    signatures = effective_signatures(part)
    old_key = signatures[index].key_signature
    key_before = None if index == 0 else signatures[index - 1].key_signature
    holds_anyway = new_key == (key_before or NO_ACCIDENTALS)
    measures = [part.measures[index]]
    printed_keys = [None if holds_anyway else new_key]
    for previous, measure in pairwise(part.measures[index:]):
        printed_key = measure.printed_key_signature
        is_another_key = printed_key not in (None, old_key)
        is_old_key_mid_line = printed_key is not None and not _starts_a_system(
            measure=measure, previous=previous
        )
        if is_another_key or is_old_key_mid_line:
            break
        measures.append(measure)
        printed_keys.append(None if printed_key is None else new_key)
    return _KeyRun(
        measures=tuple(measures),
        old_key=old_key,
        new_key=new_key,
        printed_keys=tuple(printed_keys),
    )


def _starts_a_system(*, measure: Measure, previous: Measure) -> bool:
    """A key written again at the start of a line is the same key, not a change."""
    place = (measure.provenance.page_number, measure.provenance.system_number)
    previous_place = (previous.provenance.page_number, previous.provenance.system_number)
    return place != previous_place


def _bars_after_change(*, scores: KeyChangeScores, runs: list[_KeyRun]) -> dict[ElementId, Measure]:
    """Every bar the change stores, as it shall be."""
    shown_bars = _bars_by_id(scores.shown)
    slip_corrected_bars = _bars_by_id(scores.slip_corrected)
    changed_bars = {
        bar_id: shown_bars[bar_id]
        for bar_id, saved_bar in _bars_by_id(scores.saved).items()
        if slip_corrected_bars[bar_id] != saved_bar
    }
    kept_ids = _ids_tied_beyond_the_runs(score=scores.shown, runs=runs)
    for run in runs:
        key_repitch = KeyRepitch(old_key=run.old_key, new_key=run.new_key, kept_ids=kept_ids)
        for measure, printed_key in zip(run.measures, run.printed_keys, strict=True):
            # To keep the notes as they are instead, do not repitch them here.
            repitched = measure_in_key(measure=measure, key_repitch=key_repitch)
            changed_bars[measure.element_id] = replace(repitched, printed_key_signature=printed_key)
    return changed_bars


def _voice_edits(
    *, scores: KeyChangeScores, changed_bars: dict[ElementId, Measure]
) -> list[SetVoice]:
    """One edit for each voice the new key or a corrected slip writes differently."""
    shown_bars = _bars_by_id(scores.shown)
    saved_bars = _bars_by_id(scores.saved)
    slip_corrected_bars = _bars_by_id(scores.slip_corrected)
    edits: list[SetVoice] = []
    for bar_id, changed_bar in changed_bars.items():
        versions = _BarVersions(
            new=changed_bar,
            shown=shown_bars[bar_id],
            saved=saved_bars[bar_id],
            slip_corrected=slip_corrected_bars[bar_id],
        )
        edits.extend(_changed_voice_edits(versions))
    return edits


@dataclass(frozen=True, slots=True, kw_only=True)
class _BarVersions:
    """One bar as it shall be, and as it is in each score the change is worked out from."""

    new: Measure
    shown: Measure
    saved: Measure
    slip_corrected: Measure


def _changed_voice_edits(versions: _BarVersions) -> list[SetVoice]:
    voices = zip(
        versions.new.voices,
        versions.shown.voices,
        versions.saved.voices,
        versions.slip_corrected.voices,
        strict=True,
    )
    edits: list[SetVoice] = []
    for new_voice, shown_voice, saved_voice, slip_corrected_voice in voices:
        is_changed_by_the_key = new_voice != shown_voice
        is_corrected_for_a_slip = slip_corrected_voice != saved_voice
        if is_changed_by_the_key or is_corrected_for_a_slip:
            edits.append(SetVoice(element_id=versions.new.element_id, voice=new_voice))
    return edits


def _print_edits(
    *, saved_score: Score, changed_bars: dict[ElementId, Measure], own_bar_id: ElementId
) -> list[SetPrintedKeySignature]:
    """What the other stored bars must print; the user's own bar has its own edit."""
    saved_bars = _bars_by_id(saved_score)
    edits: list[SetPrintedKeySignature] = []
    for bar_id, changed_bar in changed_bars.items():
        printed_key = changed_bar.printed_key_signature
        is_printed_otherwise = saved_bars[bar_id].printed_key_signature != printed_key
        if bar_id != own_bar_id and is_printed_otherwise:
            edits.append(SetPrintedKeySignature(element_id=bar_id, key_signature=printed_key))
    return edits


def _ids_tied_beyond_the_runs(*, score: Score, runs: list[_KeyRun]) -> frozenset[ElementId]:
    """Tied notes are one sound: a tie into or out of the changed bars keeps its pitch."""
    run_measures = chain.from_iterable(run.measures for run in runs)
    elements = chain.from_iterable(map(notes_and_rests_of_measure, run_measures))
    run_ids = {element.element_id for element in elements}
    links = tuple(links_of_score(score))
    kept_ids: set[ElementId] = set()
    for link in links:
        crosses_the_edge = (link.from_id in run_ids) != (link.to_id in run_ids)
        if crosses_the_edge:
            kept_ids.add(link.from_id)
            kept_ids.update(tied_with(links=links, element_id=link.from_id))
    return frozenset(kept_ids)


def _bars_by_id(score: Score) -> dict[ElementId, Measure]:
    measures = chain.from_iterable(part.measures for part in score.parts)
    return {measure.element_id: measure for measure in measures}

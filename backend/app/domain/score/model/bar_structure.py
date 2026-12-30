"""Add a bar to every part, or take one out of every part."""

from dataclasses import dataclass, replace

from app.domain.score.basics.duration import Duration, NoteValue
from app.domain.score.basics.element_id import element_id_from_text, voice_id_of_bar
from app.domain.score.basics.provenance import ProvenanceOrigin
from app.domain.score.marks.directions import ClefChange
from app.domain.score.model.events import Chord, Event, Note, Rest
from app.domain.score.model.measure import Measure, StaffClef, Voice
from app.domain.score.model.score import Part, Score, part_with_measures


@dataclass(frozen=True, slots=True, kw_only=True)
class NewBar:
    """Where an empty bar goes.

    Attributes:
        index: The position it gets; the bars from there on move right.
        neighbour_index: The bar it takes its voices and its place on the page from.
        number: The number in its id, `P1-pg1-m901`, that no other bar has.
    """

    index: int
    neighbour_index: int
    number: int


def score_with_bar_inserted(*, score: Score, new_bar: NewBar) -> Score:
    """A bar of full-measure rests in every part."""
    parts = tuple(_part_with_bar_inserted(part=part, new_bar=new_bar) for part in score.parts)
    return replace(score, parts=parts)


def score_with_bar_removed(*, score: Score, index: int) -> Score:
    """The score without this bar; what holds beyond it stays.

    A slur or hairpin that lost an end is dropped.
    """
    parts = tuple(_part_with_bar_removed(part=part, index=index) for part in score.parts)
    return replace(score, parts=parts)


def _part_with_bar_inserted(*, part: Part, new_bar: NewBar) -> Part:
    measures = list(part.measures)
    bar = _empty_bar(neighbour=measures[new_bar.neighbour_index], number=new_bar.number)
    is_new_end = new_bar.index == len(measures)
    if _is_new_page_start(measures=measures, new_bar=new_bar):
        # The piece and each page still start with their signs, which the key checks read.
        first = measures[new_bar.index]
        bar = replace(
            bar,
            printed_time_signature=first.printed_time_signature,
            printed_key_signature=first.printed_key_signature,
            printed_clefs=first.printed_clefs,
        )
        measures[new_bar.index] = replace(
            first, printed_time_signature=None, printed_key_signature=None, printed_clefs=()
        )
    if is_new_end:
        bar = replace(bar, closing_bar_line=measures[-1].closing_bar_line)
        measures[-1] = replace(measures[-1], closing_bar_line=None)
    measures.insert(new_bar.index, bar)
    return _part_numbered_anew(part=part, measures=measures)


def _is_new_page_start(*, measures: list[Measure], new_bar: NewBar) -> bool:
    """Whether the new bar goes before the bar it stands next to, which starts a page."""
    if new_bar.index != new_bar.neighbour_index:
        return False
    if new_bar.index == 0:
        return True
    page_before = measures[new_bar.index - 1].provenance.page_number
    return page_before != measures[new_bar.index].provenance.page_number


def _empty_bar(*, neighbour: Measure, number: int) -> Measure:
    part_and_page = neighbour.element_id.rsplit("-", maxsplit=1)[0]
    measure_id = element_id_from_text(f"{part_and_page}-m{number}")
    # Nothing was padded here: the user added the bar, and can enter notes in it.
    provenance = replace(neighbour.provenance, confidence=1.0, origin=ProvenanceOrigin.READ)
    voices: list[Voice] = []
    for voice in neighbour.voices:
        voice_id = voice_id_of_bar(measure_id=measure_id, voice_number=voice.voice_number)
        rest = Rest(
            element_id=element_id_from_text(f"{voice_id}-e1"),
            duration=Duration(note_value=NoteValue.WHOLE),
            is_full_measure=True,
            provenance=provenance,
        )
        voices.append(replace(voice, events=(rest,), events_as_read=None))
    return Measure(element_id=measure_id, index=0, voices=tuple(voices), provenance=provenance)


def _part_with_bar_removed(*, part: Part, index: int) -> Part:
    measures = list(part.measures)
    removed = measures.pop(index)
    if index < len(measures):
        measures[index] = _taking_over_from(bar=measures[index], removed=removed)
    if index > 0:
        before = measures[index - 1]
        measures[index - 1] = _closing_for(bar=before, removed=removed)
    return _part_numbered_anew(part=part, measures=measures)


def _taking_over_from(*, bar: Measure, removed: Measure) -> Measure:
    """The next bar takes what held from the removed one on, unless it prints its own.

    That is its signs, its last clef, its repeat start, its segno and its coda.
    """
    repeat_marks = bar.repeat_marks
    if removed.repeat_marks.starts_repeat and not _is_one_bar_repeat(removed):
        repeat_marks = replace(repeat_marks, starts_repeat=True)
    jump_marks = replace(
        bar.jump_marks,
        has_segno=bar.jump_marks.has_segno or removed.jump_marks.has_segno,
        starts_coda=bar.jump_marks.starts_coda or removed.jump_marks.starts_coda,
    )
    return replace(
        bar,
        printed_time_signature=bar.printed_time_signature or removed.printed_time_signature,
        printed_key_signature=bar.printed_key_signature or removed.printed_key_signature,
        printed_clefs=_clefs_taken_over(bar=bar, removed=removed),
        repeat_marks=repeat_marks,
        jump_marks=jump_marks,
    )


def _clefs_taken_over(*, bar: Measure, removed: Measure) -> tuple[StaffClef, ...]:
    """Per staff the next bar's own clef, else the one in force where the removed bar ends."""
    clefs = {clef.staff_number: clef for clef in removed.printed_clefs}
    changes = [mark for mark in removed.directions if isinstance(mark, ClefChange)]
    for change in sorted(changes, key=lambda mark: mark.place.offset):
        staff_number = change.place.staff_number
        clefs[staff_number] = StaffClef(staff_number=staff_number, clef=change.clef)
    for clef in bar.printed_clefs:
        clefs[clef.staff_number] = clef
    return tuple(clefs[staff_number] for staff_number in sorted(clefs))


def _closing_for(*, bar: Measure, removed: Measure) -> Measure:
    """The bar before closes what the removed one closed, and ties to its notes no longer.

    That is its repeat end, its bar line, its "To Coda", "Fine" and D.C. or D.S.
    """
    repeat_marks = bar.repeat_marks
    if removed.repeat_marks.ends_repeat and not _is_one_bar_repeat(removed):
        repeat_marks = replace(repeat_marks, ends_repeat=True)
    jump_marks = replace(
        bar.jump_marks,
        leaves_for_coda=bar.jump_marks.leaves_for_coda or removed.jump_marks.leaves_for_coda,
        ends_at_fine=bar.jump_marks.ends_at_fine or removed.jump_marks.ends_at_fine,
        jump=removed.jump_marks.jump or bar.jump_marks.jump,
    )
    tied_into = _voice_numbers_starting_with_a_note(removed)
    voices = tuple(
        _voice_without_last_ties(voice) if voice.voice_number in tied_into else voice
        for voice in bar.voices
    )
    return replace(
        bar,
        voices=voices,
        repeat_marks=repeat_marks,
        jump_marks=jump_marks,
        closing_bar_line=removed.closing_bar_line or bar.closing_bar_line,
    )


def _is_one_bar_repeat(measure: Measure) -> bool:
    """Such a repeat goes with its bar: its signs would repeat other bars on a neighbour."""
    return measure.repeat_marks.starts_repeat and measure.repeat_marks.ends_repeat


def _voice_numbers_starting_with_a_note(measure: Measure) -> set[int]:
    """The voices a tie from the bar before can lead into."""
    return {
        voice.voice_number
        for voice in measure.voices
        if voice.events and isinstance(voice.events[0], Note | Chord)
    }


def _voice_without_last_ties(voice: Voice) -> Voice:
    if not voice.events:
        return voice
    last = voice.events[-1]
    return replace(voice, events=(*voice.events[:-1], _untied_event(last)))


def _untied_event(event: Event) -> Event:
    """The note or chord without a tie to what follows."""
    match event:
        case Note():
            return replace(event, tied_to_next=False)
        case Chord():
            return Chord(notes=tuple(replace(note, tied_to_next=False) for note in event.notes))
        case Rest():
            return event


def _part_numbered_anew(*, part: Part, measures: list[Measure]) -> Part:
    numbered = tuple(replace(measure, index=index) for index, measure in enumerate(measures))
    return part_with_measures(part=part, measures=numbered)

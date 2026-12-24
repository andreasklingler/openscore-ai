"""Dynamics, words, clef changes, articulations, slurs and hairpins in the score model."""

from dataclasses import replace
from fractions import Fraction

import pytest

from app.domain.review.handling.apply_fix import (
    apply_score_edit,
)
from app.domain.review.model.edits import (
    RemoveEvent,
    ReplaceEvent,
    RestoreReadEvents,
)
from app.domain.review.rule_checks.basics.check_context import (
    build_check_context,
)
from app.domain.review.rule_checks.basics.settings import (
    RuleCheckSettings,
)
from app.domain.review.rule_checks.structure.page_break_signatures import (
    check_page_break_signatures,
)
from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.provenance import (
    NoteReading,
    RestReading,
)
from app.domain.score.basics.signatures import (
    Clef,
    StaffClef,
)
from app.domain.score.marks.articulation import (
    Articulation,
)
from app.domain.score.marks.directions import (
    ClefChange,
    DirectionPlace,
    Dynamic,
    DynamicMark,
    RehearsalMark,
    WordsMark,
)
from app.domain.score.marks.spanners import (
    Spanner,
    SpannerEndKind,
    SpannerKind,
    UnpairedSpannerEnd,
)
from app.domain.score.model.events import (
    Note,
    Rest,
    notes_of_event,
)
from app.domain.score.model.score import (
    Part,
    Score,
    part_with_measures,
)
from app.domain.score.views.effective_signatures import (
    effective_signatures,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.storage.formats.stored_score import (
    CURRENT_SCORE_FORMAT_VERSION,
    stored_score_from_json,
)
from app.storage.formats.stored_score_conversion import (
    score_from_stored_score,
    stored_score_from_score,
)
from tests.support.sample_scores import score_with_a_short_middle_measure

FIRST_NOTE_ID = element_id_from_text("P1-pg1-m1-v1-e1")
SECOND_NOTE_ID = element_id_from_text("P1-pg1-m1-v1-e2")
QUARTER = Duration(note_value=NoteValue.QUARTER)


def _slur() -> Spanner:
    return Spanner(
        kind=SpannerKind.SLUR, start_element_id=FIRST_NOTE_ID, end_element_id=SECOND_NOTE_ID
    )


def _score_with_every_mark() -> Score:
    score = score_with_a_short_middle_measure()
    part = score.parts[0]
    first_measure = part.measures[0]
    voice = first_measure.voices[0]
    first_note = voice.events[0]
    assert isinstance(first_note, Note)
    marked_note = replace(first_note, articulations=(Articulation.STACCATO, Articulation.FERMATA))
    directions = (
        DynamicMark(place=DirectionPlace(), dynamic=Dynamic.MF),
        WordsMark(place=DirectionPlace(), text="Getragenes Zeitmaß"),
        RehearsalMark(place=DirectionPlace(), text="E"),
        ClefChange(place=DirectionPlace(offset=Fraction(1, 2)), clef=Clef.BASS),
    )
    marked_measure = replace(
        first_measure,
        voices=(replace(voice, events=(marked_note, *voice.events[1:])),),
        directions=directions,
    )
    marked_part = replace(part, measures=(marked_measure, *part.measures[1:]), spanners=(_slur(),))
    return replace(score, parts=(marked_part,))


def _first_note(score: Score) -> Note:
    return notes_of_event(score.parts[0].measures[0].voices[0].events[0])[0]


def test_marks_survive_being_stored_and_read_back() -> None:
    score = _score_with_every_mark()

    json_text = stored_score_from_score(score).model_dump_json()
    read_back = score_from_stored_score(stored_score_from_json(json_text))

    assert read_back == score
    assert stored_score_from_json(json_text).format_version == CURRENT_SCORE_FORMAT_VERSION


def test_a_score_without_marks_is_stored_without_the_new_fields() -> None:
    json_text = stored_score_from_score(score_with_a_short_middle_measure()).model_dump_json()

    assert not any(name in json_text for name in ("articulations", "directions", "spanners"))


def test_replacing_a_note_keeps_its_marks_and_slur() -> None:
    reading = NoteReading(
        pitch=Pitch(step=Step.D, alteration=0, octave=4), duration=QUARTER, tied_to_next=False
    )
    edit = ReplaceEvent(element_id=FIRST_NOTE_ID, replacement=reading)

    edited = apply_score_edit(score=_score_with_every_mark(), edit=edit)

    assert _first_note(edited).articulations == (Articulation.STACCATO, Articulation.FERMATA)
    assert edited.parts[0].spanners == (_slur(),)


def test_a_note_replaced_by_a_rest_keeps_the_spanner_end() -> None:
    reading = RestReading(duration=QUARTER, is_full_measure=False)
    edit = ReplaceEvent(element_id=FIRST_NOTE_ID, replacement=reading)

    edited = apply_score_edit(score=_score_with_every_mark(), edit=edit)

    assert isinstance(edited.parts[0].measures[0].voices[0].events[0], Rest)
    assert edited.parts[0].spanners == (_slur(),)


@pytest.mark.parametrize(
    "reading",
    [
        RestReading(duration=QUARTER, is_full_measure=False),
        NoteReading(
            pitch=Pitch(step=Step.D, alteration=0, octave=4), duration=QUARTER, tied_to_next=False
        ),
    ],
)
def test_a_fermata_stays_when_a_rest_is_replaced(reading: RestReading | NoteReading) -> None:
    first_edit = ReplaceEvent(
        element_id=FIRST_NOTE_ID,
        replacement=RestReading(duration=QUARTER, is_full_measure=False),
    )
    # The marked note carries a fermata, so it first becomes a rest with one.
    with_rest = apply_score_edit(score=_score_with_every_mark(), edit=first_edit)

    score = apply_score_edit(
        score=with_rest, edit=ReplaceEvent(element_id=FIRST_NOTE_ID, replacement=reading)
    )

    element = score.parts[0].measures[0].voices[0].events[0]
    if isinstance(element, Rest):
        assert element.has_fermata
    else:
        assert notes_of_event(element)[0].articulations == (Articulation.FERMATA,)


def test_removing_a_note_drops_the_spanners_that_end_on_it() -> None:
    edit = RemoveEvent(element_id=SECOND_NOTE_ID)

    edited = apply_score_edit(score=_score_with_every_mark(), edit=edit)

    assert edited.parts[0].spanners == ()


def test_a_clef_change_counts_from_the_next_measure_on() -> None:
    part = _score_with_every_mark().parts[0]

    signatures = effective_signatures(part)

    assert signatures[0].clef_on_staff(1) != Clef.BASS
    assert signatures[1].clef_on_staff(1) == Clef.BASS


def test_the_last_of_two_clef_changes_counts() -> None:
    part = _score_with_every_mark().parts[0]
    directions = (
        ClefChange(place=DirectionPlace(offset=Fraction(3, 4)), clef=Clef.ALTO),
        ClefChange(place=DirectionPlace(offset=Fraction(1, 4)), clef=Clef.BASS),
    )
    first_measure = replace(part.measures[0], directions=directions)

    signatures = effective_signatures(replace(part, measures=(first_measure, *part.measures[1:])))

    assert signatures[1].clef_on_staff(1) == Clef.ALTO


def test_a_page_ending_in_a_changed_clef_matches_a_next_page_printing_it() -> None:
    part = _score_with_every_mark().parts[0]
    first_measure, second_measure, third_measure = part.measures
    next_page = replace(second_measure.provenance, page_number=2)
    second_measure = replace(
        second_measure,
        printed_clefs=(StaffClef(staff_number=1, clef=Clef.BASS),),
        provenance=next_page,
    )
    third_measure = replace(third_measure, provenance=next_page)
    changed_part = replace(part, measures=(first_measure, second_measure, third_measure))
    context = build_check_context(
        score=Score(parts=(changed_part,)),
        settings=RuleCheckSettings(),
        failed_page_numbers=frozenset(),
    )

    issues = check_page_break_signatures(context)

    assert issues == ()


def test_undoing_a_bar_correction_brings_the_slur_back() -> None:
    part = _score_with_every_mark().parts[0]
    first_measure = part.measures[0]
    voice = first_measure.voices[0]
    corrected_voice = replace(
        voice, events=(voice.events[0], *voice.events[2:]), events_as_read=voice.events
    )
    corrected_measure = replace(first_measure, voices=(corrected_voice,))
    corrected_part = part_with_measures(part=part, measures=(corrected_measure, *part.measures[1:]))
    edit = RestoreReadEvents(element_id=first_measure.element_id, voice_number=1)

    restored = apply_score_edit(score=Score(parts=(corrected_part,)), edit=edit)

    assert corrected_part.spanners == (_slur(),)
    assert restored.parts[0].spanners == (_slur(),)


def test_a_spanner_to_a_missing_element_is_rejected() -> None:
    part: Part = score_with_a_short_middle_measure().parts[0]
    missing_end = Spanner(
        kind=SpannerKind.CRESCENDO,
        start_element_id=FIRST_NOTE_ID,
        end_element_id=element_id_from_text("P1-pg9-m1-v1-e1"),
    )

    with pytest.raises(InvalidDomainValueError, match="both ends of a spanner"):
        replace(part, spanners=(missing_end,))


def test_a_hairpin_may_start_and_end_on_one_note() -> None:
    hairpin = Spanner(
        kind=SpannerKind.DIMINUENDO, start_element_id=FIRST_NOTE_ID, end_element_id=FIRST_NOTE_ID
    )

    assert hairpin.start_element_id == hairpin.end_element_id


def test_a_slur_on_one_note_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="two notes"):
        Spanner(kind=SpannerKind.SLUR, start_element_id=FIRST_NOTE_ID, end_element_id=FIRST_NOTE_ID)


def test_a_clef_change_at_the_start_of_a_measure_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="printed clef"):
        ClefChange(place=DirectionPlace(), clef=Clef.BASS)


def test_a_direction_before_the_measure_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError, match="offset"):
        DirectionPlace(offset=Fraction(-1, 4))


def test_a_mark_listed_twice_on_a_note_is_rejected() -> None:
    note = _first_note(score_with_a_short_middle_measure())

    with pytest.raises(InvalidDomainValueError, match="articulations"):
        replace(note, articulations=(Articulation.ACCENT, Articulation.ACCENT))


def _score_with_an_unpaired_end() -> Score:
    score = score_with_a_short_middle_measure()
    part = score.parts[0]
    unpaired_end = UnpairedSpannerEnd(
        element_id=_slur().start_element_id, kind=SpannerEndKind.SLUR_START
    )
    return replace(score, parts=(replace(part, unpaired_spanner_ends=(unpaired_end,)),))


def test_an_unpaired_end_survives_being_stored_and_read_back() -> None:
    score = _score_with_an_unpaired_end()

    json_text = stored_score_from_score(score).model_dump_json()

    assert score_from_stored_score(stored_score_from_json(json_text)) == score


def test_removing_a_note_drops_its_unpaired_end() -> None:
    score = _score_with_an_unpaired_end()

    edited = apply_score_edit(score=score, edit=RemoveEvent(element_id=_slur().start_element_id))

    assert edited.parts[0].unpaired_spanner_ends == ()


def test_an_unpaired_end_on_a_missing_element_is_rejected() -> None:
    part = score_with_a_short_middle_measure().parts[0]
    missing_end = UnpairedSpannerEnd(
        element_id=element_id_from_text("P1-pg9-m1-v1-e1"), kind=SpannerEndKind.SLUR_END
    )

    with pytest.raises(InvalidDomainValueError, match="unpaired end"):
        replace(part, unpaired_spanner_ends=(missing_end,))

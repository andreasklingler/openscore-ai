"""Marks from the AI output into pages and the assembled score."""

from fractions import Fraction

import pytest

from app.domain.assembly.voice_assembly import (
    assemble_score_from_voiced_pages,
)
from app.domain.jobs.job import (
    PageFailureReason,
)
from app.domain.parts.part_assignment import (
    PartAssignment,
)
from app.domain.score.basics.duration import (
    TupletRatio,
)
from app.domain.score.basics.signatures import (
    Clef,
)
from app.domain.score.marks.articulation import (
    Articulation,
)
from app.domain.score.marks.closing_bar_line import (
    ClosingBarLine,
)
from app.domain.score.marks.directions import (
    ClefChange,
    DynamicMark,
    WordsMark,
)
from app.domain.score.marks.jumps import (
    JumpInstruction,
    JumpMarks,
)
from app.domain.score.marks.repeats import (
    RepeatMarks,
)
from app.domain.score.marks.spanners import (
    SpannerKind,
)
from app.domain.score.model.events import (
    Rest,
    notes_of_event,
)
from app.domain.score.model.score import (
    Part,
)
from app.domain.sheet.pages import (
    FailedPage,
    MultiStaffPage,
)
from app.llm.transcription.conversion.marked_page_conversion import (
    multi_staff_page_from_marked_output,
)
from app.llm.transcription.schemas.marked_output_schema import (
    MarkedPageOutput,
)
from tests.unit.llm.transcription.sample_marked_outputs import (
    keyboard_assignment,
    sample_marked_measure_output,
    sample_marked_staff_page_output,
    sample_marked_voice_output,
    sample_signs_output,
    sample_two_staff_page_output,
    split_staff_assignment,
    whole_staff_assignment,
)
from tests.unit.llm.transcription.sample_outputs import (
    JsonObject,
    sample_note_output,
    sample_rest_output,
)
from tests.unit.llm.transcription.sample_voiced_outputs import sample_chord_output


def _marked_measure(
    *,
    notes: int = 2,
    marks: list[tuple[int, str]] | None = None,
    directions: list[JsonObject] | None = None,
) -> JsonObject:
    """A measure of quarter notes in voice 1."""
    voice = sample_marked_voice_output(
        events=[sample_note_output() for _ in range(notes)],
        marks=[{"event_number": number, "mark": mark} for number, mark in marks or []],
    )
    return sample_marked_measure_output(voice=voice, directions=directions or [])


def _page(*, page_number: int, measures: list[JsonObject]) -> MultiStaffPage:
    output = MarkedPageOutput.model_validate(sample_marked_staff_page_output(measures=measures))
    return multi_staff_page_from_marked_output(output=output, page_number=page_number)


def _parts(
    *, pages: list[list[JsonObject]], assignment: PartAssignment | None = None
) -> tuple[Part, ...]:
    """Assemble a score of one staff; each entry of `pages` holds one page's measures."""
    assignment = assignment or whole_staff_assignment(page_count=len(pages))
    read_pages = [
        _page(page_number=number, measures=measures)
        for number, measures in enumerate(pages, start=1)
    ]
    return assemble_score_from_voiced_pages(pages=read_pages, part_assignment=assignment).parts


def _spanner_ends(part: Part) -> list[tuple[SpannerKind, str, str]]:
    return [
        (spanner.kind, spanner.start_element_id, spanner.end_element_id)
        for spanner in part.spanners
    ]


def test_articulations_go_on_their_notes() -> None:
    measure = _marked_measure(marks=[(2, "staccato"), (2, "staccato"), (9, "accent")])

    part = _parts(pages=[[measure]])[0]

    events = part.measures[0].voices[0].events
    assert [notes_of_event(event)[0].articulations for event in events] == [
        (),
        (Articulation.STACCATO,),
    ]


def test_a_slur_and_a_hairpin_run_on_across_measures() -> None:
    measures = [
        _marked_measure(marks=[(2, "slur_start"), (2, "crescendo_start")]),
        _marked_measure(marks=[(1, "slur_end"), (2, "hairpin_end")]),
    ]

    part = _parts(pages=[measures])[0]

    assert _spanner_ends(part) == [
        (SpannerKind.SLUR, "P1-pg1-m1-v1-e2", "P1-pg1-m2-v1-e1"),
        (SpannerKind.CRESCENDO, "P1-pg1-m1-v1-e2", "P1-pg1-m2-v1-e2"),
    ]


def test_a_slur_runs_on_to_the_next_page() -> None:
    first_page = [_marked_measure(marks=[(2, "slur_start")])]
    second_page = [_marked_measure(marks=[(1, "slur_end")])]

    part = _parts(pages=[first_page, second_page])[0]

    assert _spanner_ends(part) == [(SpannerKind.SLUR, "P1-pg1-m1-v1-e2", "P1-pg2-m1-v1-e1")]


def test_nothing_reaches_across_a_page_that_was_not_read() -> None:
    assignment = whole_staff_assignment(page_count=3)
    pages = [
        _page(page_number=1, measures=[_marked_measure(marks=[(2, "slur_start")])]),
        FailedPage(page_number=2, reason=PageFailureReason.INVALID_OUTPUT),
        _page(page_number=3, measures=[_marked_measure(marks=[(1, "slur_end")])]),
    ]

    score = assemble_score_from_voiced_pages(pages=pages, part_assignment=assignment)

    assert score.parts[0].spanners == ()


def test_ends_without_a_partner_are_dropped() -> None:
    measure = _marked_measure(marks=[(1, "slur_end"), (1, "hairpin_end"), (2, "slur_start")])

    part = _parts(pages=[[measure]])[0]

    assert part.spanners == ()


def test_a_hairpin_ends_where_the_next_one_starts() -> None:
    measure = _marked_measure(
        notes=3,
        marks=[
            (1, "crescendo_start"),
            (2, "diminuendo_start"),
            (2, "hairpin_end"),
            (3, "hairpin_end"),
        ],
    )

    part = _parts(pages=[[measure]])[0]

    assert _spanner_ends(part) == [
        (SpannerKind.CRESCENDO, "P1-pg1-m1-v1-e1", "P1-pg1-m1-v1-e2"),
        (SpannerKind.DIMINUENDO, "P1-pg1-m1-v1-e2", "P1-pg1-m1-v1-e3"),
    ]


def test_a_hairpin_may_start_and_end_on_one_note() -> None:
    measure = _marked_measure(marks=[(1, "crescendo_start"), (1, "hairpin_end")])

    part = _parts(pages=[[measure]])[0]

    assert _spanner_ends(part) == [(SpannerKind.CRESCENDO, "P1-pg1-m1-v1-e1", "P1-pg1-m1-v1-e1")]


def test_both_parts_of_a_split_staff_get_the_marks_of_a_unison_measure() -> None:
    measure = _marked_measure(
        marks=[(1, "slur_start"), (2, "slur_end"), (1, "accent")],
        directions=[{"kind": "dynamic", "event_number": 1, "dynamic": "f"}],
    )

    soprano, alto = _parts(pages=[[measure]], assignment=split_staff_assignment())

    assert _spanner_ends(soprano) == [(SpannerKind.SLUR, "P1-pg1-m1-v1-e1", "P1-pg1-m1-v1-e2")]
    assert _spanner_ends(alto) == [(SpannerKind.SLUR, "P2-pg1-m1-v1-e1", "P2-pg1-m1-v1-e2")]
    assert len(soprano.measures[0].directions) == 1
    assert len(alto.measures[0].directions) == 1


def test_marks_of_the_lower_keyboard_staff_go_to_staff_two_of_the_part() -> None:
    upper = _marked_measure()
    lower = _marked_measure(
        marks=[(1, "slur_start"), (2, "slur_end")],
        directions=[{"kind": "dynamic", "event_number": 1, "dynamic": "p"}],
    )
    output = MarkedPageOutput.model_validate(sample_two_staff_page_output(upper=upper, lower=lower))
    page = multi_staff_page_from_marked_output(output=output, page_number=1)

    score = assemble_score_from_voiced_pages(pages=[page], part_assignment=keyboard_assignment())

    part = score.parts[0]
    assert [direction.place.staff_number for direction in part.measures[0].directions] == [2]
    assert _spanner_ends(part) == [(SpannerKind.SLUR, "P1-pg1-m1-v2-e1", "P1-pg1-m1-v2-e2")]


def test_every_note_of_a_chord_gets_its_mark() -> None:
    voice = sample_marked_voice_output(
        events=[sample_chord_output(pitches=["C4", "E4"])],
        marks=[{"event_number": 1, "mark": "accent"}],
    )
    measure = sample_marked_measure_output(voice=voice, directions=[])

    part = _parts(pages=[[measure]])[0]

    notes = notes_of_event(part.measures[0].voices[0].events[0])
    assert [note.articulations for note in notes] == [(Articulation.ACCENT,)] * 2


def test_a_slur_end_on_a_rest_is_dropped_and_a_hairpin_end_is_kept() -> None:
    events = [sample_note_output(), sample_rest_output()]
    voice = sample_marked_voice_output(
        events=events,
        marks=[
            {"event_number": 1, "mark": "slur_start"},
            {"event_number": 1, "mark": "crescendo_start"},
            {"event_number": 2, "mark": "slur_end"},
            {"event_number": 2, "mark": "hairpin_end"},
        ],
    )
    measure = sample_marked_measure_output(voice=voice, directions=[])

    part = _parts(pages=[[measure]])[0]

    assert _spanner_ends(part) == [(SpannerKind.CRESCENDO, "P1-pg1-m1-v1-e1", "P1-pg1-m1-v1-e2")]


def test_no_slur_reaches_across_a_rest() -> None:
    rest_voice = sample_marked_voice_output(events=[sample_rest_output()], marks=[])
    measures = [
        _marked_measure(marks=[(2, "slur_start")]),
        sample_marked_measure_output(voice=rest_voice, directions=[]),
        _marked_measure(marks=[(1, "slur_end")]),
    ]

    part = _parts(pages=[measures])[0]

    assert part.spanners == ()


def test_directions_stand_at_the_start_of_their_event() -> None:
    measure = _marked_measure(
        directions=[
            {"kind": "words", "event_number": 1, "text": " Langsam "},
            {"kind": "dynamic", "event_number": 2, "dynamic": "p"},
            {"kind": "clef_change", "event_number": 2, "clef": "bass"},
            {"kind": "rehearsal", "event_number": 1, "text": "  "},
            {"kind": "dynamic", "event_number": 3, "dynamic": "ff"},
        ]
    )

    directions = _parts(pages=[[measure]])[0].measures[0].directions

    words, dynamic, clef_change = directions
    assert isinstance(words, WordsMark)
    assert words.text == "Langsam"
    assert words.place.offset == 0
    assert isinstance(dynamic, DynamicMark)
    assert dynamic.place.offset == Fraction(1, 4)
    assert isinstance(clef_change, ClefChange)
    assert clef_change.clef == Clef.BASS


def test_marks_of_a_multi_measure_rest_stand_on_its_first_measure() -> None:
    full_measure_rest = sample_rest_output() | {"is_full_measure": True}
    voice = sample_marked_voice_output(events=[full_measure_rest], marks=[])
    measure = sample_marked_measure_output(
        voice=voice,
        directions=[{"kind": "rehearsal", "event_number": 1, "text": "E"}],
        multi_measure_rest_count=3,
    )

    part = _parts(pages=[[measure]])[0]

    assert [len(measure.directions) for measure in part.measures] == [1, 0, 0]


def test_ends_without_a_partner_are_kept_for_the_review() -> None:
    first_measure = _marked_measure(
        notes=4, marks=[(1, "slur_end"), (2, "hairpin_end"), (3, "crescendo_start")]
    )
    second_measure = _marked_measure(marks=[(1, "diminuendo_start"), (2, "slur_start")])

    (part,) = _parts(pages=[[first_measure, second_measure]])

    assert [(end.element_id, end.kind.value) for end in part.unpaired_spanner_ends] == [
        ("P1-pg1-m1-v1-e1", "slur_end"),
        ("P1-pg1-m1-v1-e2", "hairpin_end"),
        ("P1-pg1-m1-v1-e3", "crescendo_start"),
        ("P1-pg1-m2-v1-e2", "slur_start"),
        ("P1-pg1-m2-v1-e1", "diminuendo_start"),
    ]


def _triplet_measure(*, tuplets: list[JsonObject]) -> JsonObject:
    """Three notes in voice 1, with a dynamic at the third."""
    voice = sample_marked_voice_output(events=[sample_note_output() for _ in range(3)], marks=[])
    voice["tuplets"] = [*tuplets]
    dynamic: JsonObject = {"kind": "dynamic", "event_number": 3, "dynamic": "p"}
    return sample_marked_measure_output(voice=voice, directions=[dynamic])


def _tuplet(*, events: tuple[int, int], actual: int = 3) -> JsonObject:
    """A tuplet in the time of two over the events from the first to the last of `events`."""
    first, last = events
    return {
        "first_event_number": first,
        "last_event_number": last,
        "actual_notes": actual,
        "normal_notes": 2,
    }


def test_a_triplet_shortens_its_notes_and_moves_what_follows() -> None:
    measure = _triplet_measure(tuplets=[_tuplet(events=(1, 3))])

    part = _parts(pages=[[measure]])[0]

    events = part.measures[0].voices[0].events
    assert [event.duration.length() for event in events] == [Fraction(1, 6)] * 3
    assert part.measures[0].directions[0].place.offset == Fraction(1, 3)


@pytest.mark.parametrize(
    "tuplet",
    [
        _tuplet(events=(2, 1)),
        _tuplet(events=(2, 4)),
        _tuplet(events=(1, 3), actual=2),
        _tuplet(events=(1, 3), actual=99),
    ],
)
def test_a_tuplet_that_fits_nowhere_is_dropped(tuplet: JsonObject) -> None:
    part = _parts(pages=[[_triplet_measure(tuplets=[tuplet])]])[0]

    events = part.measures[0].voices[0].events
    assert [event.duration.tuplet for event in events] == [None] * 3


def test_repeat_signs_and_endings_reach_the_score() -> None:
    measure = _marked_measure()
    measure["repeat"] = {
        "starts_repeat": True,
        "ends_repeat": True,
        "ending_numbers": [2, 1, 1, 40],
    }

    part = _parts(pages=[[measure]])[0]

    assert part.measures[0].repeat_marks == RepeatMarks(
        starts_repeat=True, ends_repeat=True, ending_numbers=(1, 2)
    )


def test_a_repeated_rest_ends_at_the_last_measure_it_stands_for() -> None:
    voice = sample_marked_voice_output(
        events=[sample_rest_output() | {"is_full_measure": True}], marks=[]
    )
    measure = sample_marked_measure_output(voice=voice, directions=[], multi_measure_rest_count=2)
    measure["repeat"] = {"starts_repeat": True, "ends_repeat": True, "ending_numbers": []}

    part = _parts(pages=[[measure]])[0]

    assert [measure.repeat_marks for measure in part.measures] == [
        RepeatMarks(starts_repeat=True),
        RepeatMarks(ends_repeat=True),
    ]


def test_a_chord_in_a_tuplet_and_its_alternative_readings_get_the_ratio() -> None:
    alternative: JsonObject = {
        "kind": "note",
        "pitch": "G4",
        "note_value": "quarter",
        "dots": 0,
        "tied_to_next": False,
        "confidence": 0.4,
    }
    note: JsonObject = sample_note_output()
    note["alternatives"] = [alternative]
    chord: JsonObject = sample_chord_output(pitches=("C4", "E4"))
    voice = sample_marked_voice_output(events=[note, chord], marks=[])
    voice["tuplets"] = [_tuplet(events=(1, 2))]
    measure = sample_marked_measure_output(voice=voice, directions=[])

    events = _parts(pages=[[measure]])[0].measures[0].voices[0].events

    ratio = TupletRatio(actual_notes=3, normal_notes=2)
    assert [event.duration.tuplet for event in events] == [ratio, ratio]
    [reading] = notes_of_event(events[0])[0].provenance.alternative_readings
    assert reading.reading.duration.tuplet == ratio


def test_a_full_measure_rest_is_in_no_tuplet() -> None:
    voice = sample_marked_voice_output(
        events=[sample_rest_output() | {"is_full_measure": True}], marks=[]
    )
    voice["tuplets"] = [_tuplet(events=(1, 1))]
    measure = sample_marked_measure_output(voice=voice, directions=[])

    [rest] = _parts(pages=[[measure]])[0].measures[0].voices[0].events

    assert rest.duration.tuplet is None


def test_of_two_overlapping_tuplets_only_the_first_counts() -> None:
    measure = _triplet_measure(tuplets=[_tuplet(events=(1, 2)), _tuplet(events=(2, 3))])

    events = _parts(pages=[[measure]])[0].measures[0].voices[0].events

    assert [event.duration.tuplet is None for event in events] == [False, False, True]


def test_bar_lines_jump_signs_and_a_rest_fermata_reach_the_score() -> None:
    voice = sample_marked_voice_output(
        events=[sample_rest_output()], marks=[{"event_number": 1, "mark": "fermata"}]
    )
    measure = sample_marked_measure_output(voice=voice, directions=[])
    measure["signs"] = sample_signs_output() | {
        "closing_bar_line": "final",
        "has_segno": True,
        "jump": "dal_segno_al_fine",
    }

    read = _parts(pages=[[measure]])[0].measures[0]

    assert read.closing_bar_line is ClosingBarLine.FINAL
    assert read.jump_marks == JumpMarks(has_segno=True, jump=JumpInstruction.DAL_SEGNO_AL_FINE)
    [rest] = read.voices[0].events
    assert isinstance(rest, Rest)
    assert rest.has_fermata


def test_a_repeated_rest_takes_its_end_signs_on_its_last_measure() -> None:
    voice = sample_marked_voice_output(
        events=[sample_rest_output() | {"is_full_measure": True}], marks=[]
    )
    measure = sample_marked_measure_output(voice=voice, directions=[], multi_measure_rest_count=2)
    measure["signs"] = sample_signs_output() | {
        "closing_bar_line": "double",
        "starts_coda": True,
        "ends_at_fine": True,
    }

    first, last = _parts(pages=[[measure]])[0].measures

    assert (first.closing_bar_line, first.jump_marks) == (None, JumpMarks(starts_coda=True))
    assert (last.closing_bar_line, last.jump_marks) == (
        ClosingBarLine.DOUBLE,
        JumpMarks(ends_at_fine=True),
    )

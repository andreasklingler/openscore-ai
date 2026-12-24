"""Marks in MusicXML, and dynamics and hairpins as MIDI velocities."""

from dataclasses import replace
from fractions import Fraction
from io import BytesIO
from xml.etree import ElementTree

from music21.midi import MidiFile

from app.domain.comparison.mark_comparison import (
    MarkCategory,
    count_marks,
)
from app.domain.comparison.score_comparison import (
    compared_score_from_score,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.signatures import (
    Clef,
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
    SpannerKind,
)
from app.domain.score.model.events import (
    Chord,
    Note,
)
from app.domain.score.model.score import (
    Score,
)
from app.evaluation.answers.answer_key import (
    compared_score_from_answer_key,
)
from app.exporters.notation.music21_export import (
    midi_from_score,
    musicxml_for_engraving_from_score,
    musicxml_from_score,
)
from app.exporters.pdf.pdf_export import (
    pdf_from_musicxml,
)
from app.exporters.sound.midi_settings import (
    MidiSettings,
)
from app.exporters.sound.sounding_notes import (
    sounding_voice_lines,
)
from tests.support.sample_scores import score_with_a_short_middle_measure


def _score(
    *,
    spanners: tuple[Spanner, ...] = (),
    dynamics: tuple[tuple[int, Dynamic], ...] = (),
) -> Score:
    """Three measures of quarter notes; dynamics stand at the start of the given measures."""
    score = score_with_a_short_middle_measure()
    part = score.parts[0]
    measures = list(part.measures)
    for measure_index, dynamic in dynamics:
        mark = DynamicMark(place=DirectionPlace(), dynamic=dynamic)
        measures[measure_index] = replace(measures[measure_index], directions=(mark,))
    marked_part = replace(part, measures=tuple(measures), spanners=spanners)
    return replace(score, parts=(marked_part,))


def _spanner(*, kind: SpannerKind, start: str, end: str) -> Spanner:
    return Spanner(
        kind=kind,
        start_element_id=element_id_from_text(start),
        end_element_id=element_id_from_text(end),
    )


def _velocities(score: Score) -> list[int]:
    return [note.velocity for note in sounding_voice_lines(score.parts[0])[0].notes]


def _score_with_every_mark() -> Score:
    score = _score(
        spanners=(
            _spanner(kind=SpannerKind.SLUR, start="P1-pg1-m1-v1-e1", end="P1-pg1-m1-v1-e2"),
            _spanner(kind=SpannerKind.CRESCENDO, start="P1-pg1-m1-v1-e3", end="P1-pg1-m2-v1-e1"),
            _spanner(kind=SpannerKind.DIMINUENDO, start="P1-pg1-m3-v1-e1", end="P1-pg1-m3-v1-e1"),
        )
    )
    part = score.parts[0]
    measure = part.measures[0]
    voice = measure.voices[0]
    first_note = voice.events[0]
    assert isinstance(first_note, Note)
    marked_note = replace(first_note, articulations=tuple(Articulation))
    directions = (
        DynamicMark(place=DirectionPlace(), dynamic=Dynamic.MF),
        WordsMark(place=DirectionPlace(), text="Langsam"),
        RehearsalMark(place=DirectionPlace(), text="E"),
        ClefChange(place=DirectionPlace(offset=Fraction(1, 2)), clef=Clef.BASS),
    )
    marked_measure = replace(
        measure,
        voices=(replace(voice, events=(marked_note, *voice.events[1:])),),
        directions=directions,
    )
    marked_part = replace(part, measures=(marked_measure, *part.measures[1:]))
    return replace(score, parts=(marked_part,))


def test_every_mark_is_written_to_musicxml() -> None:
    root = ElementTree.fromstring(musicxml_from_score(_score_with_every_mark()))  # noqa: S314 - our own exporter's output

    written_tags = {element.tag for element in root.iter()}
    assert written_tags >= {
        "accent",
        "staccato",
        "tenuto",
        "strong-accent",
        "breath-mark",
        "fermata",
        "slur",
        "wedge",
        "dynamics",
        "mf",
        "words",
        "rehearsal",
    }
    wedge_types = [wedge.get("type") for wedge in root.iter("wedge")]
    assert wedge_types.count("crescendo") == 1
    assert wedge_types.count("diminuendo") == 1


def test_fermatas_and_words_are_placed_above_the_staff() -> None:
    root = ElementTree.fromstring(musicxml_from_score(_score_with_every_mark()))  # noqa: S314 - our own exporter's output

    assert [fermata.get("type") for fermata in root.iter("fermata")] == ["upright"]
    words_directions = [
        direction for direction in root.iter("direction") if direction.find(".//words") is not None
    ]
    assert [direction.get("placement") for direction in words_directions] == ["above"]


def test_a_clef_change_is_written_once() -> None:
    root = ElementTree.fromstring(musicxml_from_score(_score_with_every_mark()))  # noqa: S314 - our own exporter's output

    signs = [clef.findtext("sign") for clef in root.iter("clef")]
    assert signs == ["G", "F"]


def test_notes_play_at_the_unmarked_level_without_dynamics() -> None:
    assert set(_velocities(_score())) == {90}


def test_a_dynamic_holds_until_the_next_one() -> None:
    score = _score(dynamics=((0, Dynamic.P), (2, Dynamic.FF)))

    assert _velocities(score) == [50] * 7 + [115] * 4


def test_a_sudden_accent_sounds_on_its_note_only() -> None:
    score = _score(dynamics=((0, Dynamic.P), (1, Dynamic.SFZ)))

    assert _velocities(score)[3:6] == [50, 115, 50]


def test_fp_is_loud_and_then_soft() -> None:
    score = _score(dynamics=((1, Dynamic.FP),))

    assert _velocities(score)[3:6] == [90, 105, 50]


def test_a_crescendo_rises_to_the_dynamic_it_leads_to() -> None:
    hairpin = _spanner(kind=SpannerKind.CRESCENDO, start="P1-pg1-m1-v1-e1", end="P1-pg1-m2-v1-e1")
    score = _score(spanners=(hairpin,), dynamics=((0, Dynamic.P), (1, Dynamic.F)))

    assert _velocities(score)[:5] == [50, 64, 78, 91, 105]


def test_a_diminuendo_without_a_target_falls_one_step_and_stays() -> None:
    hairpin = _spanner(kind=SpannerKind.DIMINUENDO, start="P1-pg1-m1-v1-e1", end="P1-pg1-m1-v1-e3")
    score = _score(spanners=(hairpin,))

    assert _velocities(score)[:5] == [90, 80, 70, 70, 70]


def test_midi_notes_carry_the_velocities() -> None:
    score = _score(dynamics=((0, Dynamic.PP),))
    midi_file = MidiFile()

    midi_file.readstr(
        BytesIO(
            midi_from_score(
                score=score,
                settings=MidiSettings(
                    tempo_in_quarter_notes_per_minute=100, general_midi_program=0
                ),
            )
        ).getvalue()
    )

    velocities = {
        event.velocity for track in midi_file.tracks for event in track.events if event.isNoteOn()
    }
    assert velocities == {35}


def test_a_dynamic_written_inside_a_hairpin_ends_it() -> None:
    hairpin = _spanner(kind=SpannerKind.CRESCENDO, start="P1-pg1-m1-v1-e1", end="P1-pg1-m3-v1-e1")
    score = _score(spanners=(hairpin,), dynamics=((0, Dynamic.P), (1, Dynamic.FF)))

    assert _velocities(score)[4:] == [115] * 7


def test_a_hairpin_does_not_lead_to_a_far_dynamic() -> None:
    hairpin = _spanner(kind=SpannerKind.CRESCENDO, start="P1-pg1-m1-v1-e1", end="P1-pg1-m1-v1-e1")
    score = _score(spanners=(hairpin,), dynamics=((0, Dynamic.P), (2, Dynamic.FFF)))

    assert _velocities(score)[1:7] == [70] * 6


def test_a_slur_to_a_note_removed_by_a_bar_correction_is_left_out() -> None:
    score = _score(
        spanners=(_spanner(kind=SpannerKind.SLUR, start="P1-pg1-m1-v1-e1", end="P1-pg1-m1-v1-e2"),)
    )
    part = score.parts[0]
    voice = part.measures[0].voices[0]
    corrected_voice = replace(
        voice, events=(voice.events[0], *voice.events[2:]), events_as_read=voice.events
    )
    corrected_measure = replace(part.measures[0], voices=(corrected_voice,))
    corrected_part = replace(part, measures=(corrected_measure, *part.measures[1:]))

    musicxml = musicxml_from_score(replace(score, parts=(corrected_part,)))

    assert b"<slur" not in musicxml


def test_a_direction_of_a_staff_the_part_lacks_is_written_on_the_top_staff() -> None:
    score = _score()
    part = score.parts[0]
    mark = DynamicMark(place=DirectionPlace(staff_number=2), dynamic=Dynamic.F)
    measure = replace(part.measures[0], directions=(mark,))
    marked_part = replace(part, measures=(measure, *part.measures[1:]))

    musicxml = musicxml_from_score(replace(score, parts=(marked_part,)))

    assert b"<f />" in musicxml


def test_a_chord_gets_the_marks_of_its_notes_once() -> None:
    score = _score()
    part = score.parts[0]
    voice = part.measures[0].voices[0]
    low_note = voice.events[0]
    assert isinstance(low_note, Note)
    marked_low_note = replace(low_note, articulations=(Articulation.ACCENT,))
    marked_high_note = replace(
        marked_low_note,
        element_id=element_id_from_text("P1-pg1-m1-v1-e1-n2"),
        pitch=Pitch(step=Step.E, alteration=0, octave=4),
    )
    chord = Chord(notes=(marked_low_note, marked_high_note))
    chord_voice = replace(voice, events=(chord, *voice.events[1:]))
    measure = replace(part.measures[0], voices=(chord_voice,))
    marked_part = replace(part, measures=(measure, *part.measures[1:]))

    musicxml = musicxml_from_score(replace(score, parts=(marked_part,)))

    assert musicxml.count(b"<accent") == 1


def test_only_the_marked_notes_are_coloured_in_the_print_file() -> None:
    marked_element_id = element_id_from_text("P1-pg1-m1-v1-e1")

    musicxml = musicxml_for_engraving_from_score(
        _score(), marked_element_ids=frozenset({marked_element_id})
    )

    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    coloured_ids = [note.get("id") for note in root.iter("note") if note.get("color")]
    assert coloured_ids == [marked_element_id]


def test_a_marked_score_is_engraved_as_a_pdf() -> None:
    musicxml = musicxml_for_engraving_from_score(_score_with_every_mark())

    assert pdf_from_musicxml(musicxml).startswith(b"%PDF")


def test_answer_key_reader_reads_every_mark_the_exporter_writes() -> None:
    score = _score_with_every_mark()
    answer_key = compared_score_from_answer_key(musicxml_from_score(score))
    transcribed = compared_score_from_score(score)

    counts = count_marks(
        transcribed=transcribed.parts[0].marks, answer_key=answer_key.parts[0].marks
    )

    assert {count.category for count in counts} == set(MarkCategory)
    assert all(
        count.matched_count == count.answer_key_count == count.transcribed_count for count in counts
    )

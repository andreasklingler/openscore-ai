"""Marks in MusicXML, and dynamics and hairpins as MIDI velocities."""

from dataclasses import replace
from fractions import Fraction
from io import BytesIO
from xml.etree import ElementTree

from music21.midi import MidiFile

from app.domain.comparison.compared_score import compared_score_from_score
from app.domain.comparison.mark_comparison import MarkCategory, count_marks
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.signatures import Clef
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.directions import (
    ClefChange,
    DirectionPlace,
    Dynamic,
    DynamicMark,
    RehearsalMark,
    WordsMark,
)
from app.domain.score.marks.spanners import Spanner, SpannerKind
from app.domain.score.model.events import Note
from app.domain.score.model.score import Score
from app.evaluation.answers.answer_key import compared_score_from_answer_key
from app.exporters.musicxml.music21_export import (
    midi_from_score,
    musicxml_for_engraving_from_score,
    musicxml_from_score,
)
from app.exporters.pdf.pdf_export import pdf_from_musicxml
from app.exporters.sound.midi_settings import MidiSettings
from app.exporters.sound.sounding_notes import sounding_voice_lines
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


def test_a_clef_change_is_written_once() -> None:
    root = ElementTree.fromstring(musicxml_from_score(_score_with_every_mark()))  # noqa: S314 - our own exporter's output

    signs = [clef.findtext("sign") for clef in root.iter("clef")]
    assert signs == ["G", "F"]


def test_a_dynamic_holds_until_the_next_one() -> None:
    score = _score(dynamics=((0, Dynamic.P), (2, Dynamic.FF)))

    assert _velocities(score) == [50] * 7 + [115] * 4


def test_a_crescendo_rises_to_the_dynamic_it_leads_to() -> None:
    hairpin = _spanner(kind=SpannerKind.CRESCENDO, start="P1-pg1-m1-v1-e1", end="P1-pg1-m2-v1-e1")
    score = _score(spanners=(hairpin,), dynamics=((0, Dynamic.P), (1, Dynamic.F)))

    assert _velocities(score)[:5] == [50, 64, 78, 91, 105]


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

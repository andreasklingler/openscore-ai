"""A fermata over a rest in the MusicXML export."""

from xml.etree import ElementTree

from app.domain.score.duration import Duration
from app.domain.score.events import Rest
from app.exporters.music21_export import musicxml_from_score
from tests.unit.exporters.score_builders import C4, WHOLE, measure_of, note_of, score_of


def test_a_fermata_over_a_rest_is_written() -> None:
    note = note_of(element_id="P1-pg1-m1-v1-e1", pitch=C4, duration=WHOLE)
    rest = Rest(
        element_id=note.element_id,
        duration=Duration(note_value=WHOLE.note_value),
        has_fermata=True,
        provenance=note.provenance,
    )
    measure = measure_of(index=0, events=(rest,))

    musicxml = musicxml_from_score(score_of((measure,)))

    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    [fermata] = root.iter("fermata")
    assert fermata.get("type") == "upright"

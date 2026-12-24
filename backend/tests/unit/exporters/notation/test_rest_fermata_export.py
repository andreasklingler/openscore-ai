"""A fermata over a rest in the MusicXML export."""

from dataclasses import replace
from xml.etree import ElementTree

import pytest

from app.domain.score.model.events import (
    Rest,
)
from app.exporters.notation.music21_export import (
    musicxml_from_score,
)
from tests.unit.exporters.score_builders import full_measure_rest_of, measure_of, rest_of, score_of


@pytest.mark.parametrize(
    "rest",
    [
        rest_of(element_id="P1-pg1-m1-v1-e1"),
        full_measure_rest_of("P1-pg1-m1-v1-e1"),
    ],
)
def test_a_fermata_over_a_rest_is_written(rest: Rest) -> None:
    measure = measure_of(index=0, events=(replace(rest, has_fermata=True),))

    musicxml = musicxml_from_score(score_of((measure,)))

    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    [fermata] = root.iter("fermata")
    assert fermata.get("type") == "upright"

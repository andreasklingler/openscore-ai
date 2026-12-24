import pytest

from app.exporters.notation.element_id_check import (
    ElementIdsNotWrittenError,
    require_element_ids_written_once,
)
from tests.unit.exporters.score_builders import C4, measure_of, note_of, score_of

SCORE = score_of((measure_of(index=0, events=(note_of(element_id="P1-pg1-m1-v1-e1", pitch=C4),)),))


def musicxml_with(measure_and_notes: str) -> bytes:
    document = f'<score-partwise><part id="any-part-id">{measure_and_notes}</part></score-partwise>'
    return document.encode()


def test_file_with_every_measure_and_note_id_once_passes() -> None:
    musicxml = musicxml_with('<measure id="P1-pg1-m1"><note id="P1-pg1-m1-v1-e1"/></measure>')

    require_element_ids_written_once(score=SCORE, musicxml=musicxml)


def test_missing_note_id_is_an_error() -> None:
    musicxml = musicxml_with('<measure id="P1-pg1-m1"><note id="generated-id"/></measure>')

    with pytest.raises(ElementIdsNotWrittenError, match="P1-pg1-m1-v1-e1"):
        require_element_ids_written_once(score=SCORE, musicxml=musicxml)


def test_id_written_twice_is_an_error() -> None:
    musicxml = musicxml_with(
        '<measure id="P1-pg1-m1"><note id="P1-pg1-m1-v1-e1"/><note id="P1-pg1-m1-v1-e1"/></measure>'
    )

    with pytest.raises(ElementIdsNotWrittenError, match="more than once"):
        require_element_ids_written_once(score=SCORE, musicxml=musicxml)

"""Which voices go on which sheet, and what the engraved sheet shows."""

import io
import zipfile
from dataclasses import replace

import verovio

from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.derived.long_rests import LongRest
from app.domain.score.marks.jumps import JumpMarks
from app.domain.score.model.score import Score
from app.exporters.musicxml.multiple_rests import musicxml_with_long_rests
from app.exporters.musicxml.music21_export import musicxml_for_voice_sheet_from_score
from app.exporters.pdf.pdf_export import VEROVIO_DATA_DIRECTORY
from app.services.export.voice_sheets import (
    VoiceSheetOptions,
    VoiceSheetRequest,
    voice_sheet_archive,
)
from tests.support.sample_part_scores import PartNotes, score_of_parts
from tests.unit.exporters.score_builders import (
    C4,
    full_measure_rest_of,
    measure_of,
    note_of,
    score_of,
)

ONE_SHEET_PER_STAFF = VoiceSheetOptions(
    combines_long_rests=True, turns_pages_at_rests=True, puts_shared_staff_on_one_sheet=True
)


def score_with_two_voices_on_one_staff() -> Score:
    score = score_of_parts(
        PartNotes(part_id="P1", name="Soprano", measures=("CD",)),
        PartNotes(part_id="P2", name="Alto", measures=("EF",)),
    )
    soprano, alto = score.parts
    parts = (
        replace(soprano, shares_staff_with=alto.element_id),
        replace(alto, shares_staff_with=soprano.element_id),
    )
    return replace(score, parts=parts)


def test_two_voices_of_one_staff_share_a_sheet_if_the_user_wants_it() -> None:
    request = VoiceSheetRequest(
        part_ids=(element_id_from_text("P1"), element_id_from_text("P2")),
        options=ONE_SHEET_PER_STAFF,
    )

    archive = voice_sheet_archive(
        score=score_with_two_voices_on_one_staff(), request=request, upload_file_name="Messe.pdf"
    )

    with zipfile.ZipFile(io.BytesIO(archive.content)) as zip_file:
        assert zip_file.namelist() == ["Messe-Soprano-Alto.pdf"]


def test_a_long_rest_is_drawn_as_one_bar_and_fine_stays_visible() -> None:
    rests = [(full_measure_rest_of(f"r{index}"),) for index in range(3)]
    fine_bar = replace(
        measure_of(index=3, events=rests[2]), jump_marks=JumpMarks(ends_at_fine=True)
    )
    score = score_of(
        (
            measure_of(index=0, events=(note_of(element_id="n0", pitch=C4),)),
            measure_of(index=1, events=rests[0]),
            measure_of(index=2, events=rests[1]),
            fine_bar,
        )
    )
    long_rest = LongRest(first_measure_id=score.parts[0].measures[1].element_id, bar_count=2)
    musicxml = musicxml_for_voice_sheet_from_score(score=score, voice_name="Soprano")

    combined = musicxml_with_long_rests(musicxml=musicxml, long_rests=(long_rest,))

    toolkit = verovio.toolkit()
    toolkit.setResourcePath(VEROVIO_DATA_DIRECTORY)
    toolkit.loadData(combined.decode("utf-8"))
    drawing = toolkit.renderToSVG(1)
    assert "multiRest" in drawing
    assert "Fine" in drawing

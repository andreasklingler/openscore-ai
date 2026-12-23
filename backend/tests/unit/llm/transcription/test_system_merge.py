"""Tests for joining the readings of a page's system bands."""

import pytest

from app.domain.sheet.layout import PageLayout
from app.domain.sheet.system_bands import SystemBand
from app.llm.transcription.output_schema import NoteOutput
from app.llm.transcription.system_merge import BandReading, holds_one_system, merged_page_output
from app.llm.transcription.voiced_output_schema import VoicedPageOutput
from tests.unit.llm.transcription.sample_voiced_outputs import (
    sample_one_note_voiced_page,
    validated_voiced,
)


def band_reading(*, top: float, bottom: float, title: str | None) -> BandReading:
    output = validated_voiced(sample_one_note_voiced_page()).model_copy(update={"title": title})
    band = SystemBand(top=top, bottom=bottom, layout=PageLayout(systems=()))
    return BandReading(band=band, output=output)


def first_note(output: VoicedPageOutput, *, staff_index: int) -> NoteOutput:
    event = output.staves[staff_index].measures[0].voices[0].events[0]
    assert isinstance(event, NoteOutput)
    return event


def test_systems_are_numbered_from_the_top_and_boxes_placed_on_the_page() -> None:
    upper = band_reading(top=0.0, bottom=0.5, title=None)
    lower = band_reading(top=0.4, bottom=1.0, title="Kyrie")

    merged = merged_page_output((upper, lower))

    assert [staff.system_number for staff in merged.staves] == [1, 2]
    assert merged.title == "Kyrie"
    in_band = first_note(lower.output, staff_index=0).box
    on_page = first_note(merged, staff_index=1).box
    assert on_page.y0 == pytest.approx(0.4 + in_band.y0 * 0.6)
    assert (on_page.x0, on_page.x1) == (in_band.x0, in_band.x1)


def test_a_reading_with_a_second_system_is_told_apart() -> None:
    one_system = validated_voiced(sample_one_note_voiced_page())
    second_staff = one_system.staves[0].model_copy(update={"system_number": 2})
    two_systems = one_system.model_copy(update={"staves": (*one_system.staves, second_staff)})

    assert holds_one_system(one_system)
    assert not holds_one_system(two_systems)

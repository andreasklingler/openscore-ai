from dataclasses import replace

import pytest

from app.domain.assembly.part_assembly import (
    NoMeasuresToAssembleError,
    assemble_part_from_pages,
)
from app.domain.jobs.job import (
    PageFailureReason,
)
from app.domain.parts.part_identity import (
    PartIdentity,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.basics.signatures import (
    Clef,
    KeySignature,
    StaffClef,
    TimeSignature,
)
from app.domain.score.instruments.voice_type import (
    VoiceLineType,
    VoiceType,
)
from app.domain.score.model.events import (
    Chord,
    Event,
    Note,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.domain.sheet.pages import (
    FailedPage,
    PageMeasure,
    TranscribedPage,
)
from tests.unit.domain.sample_elements import (
    MIDDLE_C,
    QUARTER,
    sample_provenance,
    sample_rest,
    sample_voice,
)

PART_IDENTITY = PartIdentity(element_id=element_id_from_text("P1"), name="Part 1")


def page_measure(element_id: str) -> PageMeasure:
    return PageMeasure(
        element_id=element_id_from_text(element_id),
        voices=(sample_voice(f"{element_id}-v1-e1"),),
        provenance=sample_provenance(),
    )


def transcribed_page(*, page_number: int, measure_count: int) -> TranscribedPage:
    measures = tuple(
        page_measure(f"P1-pg{page_number}-m{measure_number}")
        for measure_number in range(1, measure_count + 1)
    )
    return TranscribedPage(page_number=page_number, measures=measures)


def assembled_measures(pages: list[TranscribedPage | FailedPage]) -> tuple[Measure, ...]:
    return assemble_part_from_pages(pages=pages, part_identity=PART_IDENTITY).measures


def ids_and_indexes(measures: tuple[Measure, ...]) -> list[tuple[str, int]]:
    return [(measure.element_id, measure.index) for measure in measures]


def test_builds_the_part_from_the_part_identity() -> None:
    pages: list[TranscribedPage | FailedPage] = [transcribed_page(page_number=1, measure_count=1)]

    part = assemble_part_from_pages(pages=pages, part_identity=PART_IDENTITY)

    assert part.element_id == "P1"
    assert part.name == "Part 1"


def test_gives_measures_a_running_index_across_pages() -> None:
    pages: list[TranscribedPage | FailedPage] = [
        transcribed_page(page_number=1, measure_count=2),
        transcribed_page(page_number=2, measure_count=3),
    ]

    measures = assembled_measures(pages)

    assert ids_and_indexes(measures) == [
        ("P1-pg1-m1", 0),
        ("P1-pg1-m2", 1),
        ("P1-pg2-m1", 2),
        ("P1-pg2-m2", 3),
        ("P1-pg2-m3", 4),
    ]


def test_orders_pages_by_page_number() -> None:
    pages: list[TranscribedPage | FailedPage] = [
        transcribed_page(page_number=3, measure_count=1),
        transcribed_page(page_number=1, measure_count=1),
        transcribed_page(page_number=2, measure_count=1),
    ]

    measures = assembled_measures(pages)

    assert ids_and_indexes(measures) == [
        ("P1-pg1-m1", 0),
        ("P1-pg2-m1", 1),
        ("P1-pg3-m1", 2),
    ]


def test_skips_failed_pages_and_closes_the_index_gap() -> None:
    pages: list[TranscribedPage | FailedPage] = [
        transcribed_page(page_number=1, measure_count=1),
        FailedPage(page_number=2, reason=PageFailureReason.INVALID_OUTPUT),
        transcribed_page(page_number=3, measure_count=1),
    ]

    measures = assembled_measures(pages)

    assert ids_and_indexes(measures) == [("P1-pg1-m1", 0), ("P1-pg3-m1", 1)]


def test_keeps_a_tie_that_runs_over_a_page_break() -> None:
    """Guards the spec rule that assembly keeps ties over page breaks, against a rewrite."""
    tied_note = Note(
        element_id=element_id_from_text("P1-pg1-m1-v1-e1"),
        pitch=MIDDLE_C,
        duration=QUARTER,
        tied_to_next=True,
        provenance=sample_provenance(),
    )
    last_measure_of_first_page = PageMeasure(
        element_id=element_id_from_text("P1-pg1-m1"),
        voices=(Voice(voice_number=1, events=(tied_note,)),),
        provenance=sample_provenance(),
    )
    pages: list[TranscribedPage | FailedPage] = [
        TranscribedPage(page_number=1, measures=(last_measure_of_first_page,)),
        transcribed_page(page_number=2, measure_count=1),
    ]

    measures = assembled_measures(pages)

    assert measures[0].voices[0].events == (tied_note,)
    assert measures[1].element_id == "P1-pg2-m1"


def test_copies_measure_contents_and_keeps_signatures_only_where_printed() -> None:
    printed_measure = PageMeasure(
        element_id=element_id_from_text("P1-pg1-m1"),
        printed_number="12a",
        printed_time_signature=TimeSignature(beats=3, beat_unit=4),
        printed_key_signature=KeySignature(fifths=2),
        printed_clefs=(StaffClef(staff_number=1, clef=Clef.TREBLE),),
        voices=(sample_voice("P1-pg1-m1-v1-e1"),),
        provenance=sample_provenance(),
    )
    pages: list[TranscribedPage | FailedPage] = [
        TranscribedPage(page_number=1, measures=(printed_measure,)),
        transcribed_page(page_number=2, measure_count=1),
    ]

    measures = assembled_measures(pages)

    first_measure = measures[0]
    assert first_measure.printed_number == "12a"
    assert first_measure.printed_time_signature == TimeSignature(beats=3, beat_unit=4)
    assert first_measure.printed_key_signature == KeySignature(fifths=2)
    assert first_measure.printed_clefs == printed_measure.printed_clefs
    assert first_measure.voices == printed_measure.voices
    assert first_measure.provenance == printed_measure.provenance
    second_measure = measures[1]
    assert second_measure.printed_time_signature is None
    assert second_measure.printed_key_signature is None
    assert second_measure.printed_clefs == ()


def test_keeps_conflicting_signatures_as_printed() -> None:
    first_page_measure = PageMeasure(
        element_id=element_id_from_text("P1-pg1-m1"),
        printed_key_signature=KeySignature(fifths=1),
        voices=(sample_voice("P1-pg1-m1-v1-e1"),),
        provenance=sample_provenance(),
    )
    second_page_measure = PageMeasure(
        element_id=element_id_from_text("P1-pg2-m1"),
        printed_key_signature=KeySignature(fifths=-3),
        voices=(sample_voice("P1-pg2-m1-v1-e1"),),
        provenance=sample_provenance(),
    )
    pages: list[TranscribedPage | FailedPage] = [
        TranscribedPage(page_number=1, measures=(first_page_measure,)),
        TranscribedPage(page_number=2, measures=(second_page_measure,)),
    ]

    measures = assembled_measures(pages)

    assert measures[0].printed_key_signature == KeySignature(fifths=1)
    assert measures[1].printed_key_signature == KeySignature(fifths=-3)


def test_rejects_two_pages_with_the_same_page_number() -> None:
    pages: list[TranscribedPage | FailedPage] = [
        transcribed_page(page_number=1, measure_count=1),
        FailedPage(page_number=1, reason=PageFailureReason.REFUSED),
    ]

    with pytest.raises(InvalidDomainValueError, match="page numbers"):
        assemble_part_from_pages(pages=pages, part_identity=PART_IDENTITY)


def test_raises_when_every_page_failed() -> None:
    pages: list[TranscribedPage | FailedPage] = [
        FailedPage(page_number=1, reason=PageFailureReason.BUDGET_EXCEEDED),
    ]

    with pytest.raises(NoMeasuresToAssembleError):
        assemble_part_from_pages(pages=pages, part_identity=PART_IDENTITY)


def test_raises_when_the_transcribed_pages_hold_no_measure() -> None:
    pages: list[TranscribedPage | FailedPage] = [transcribed_page(page_number=1, measure_count=0)]

    with pytest.raises(NoMeasuresToAssembleError):
        assemble_part_from_pages(pages=pages, part_identity=PART_IDENTITY)


def test_raises_when_there_are_no_pages() -> None:
    with pytest.raises(NoMeasuresToAssembleError):
        assemble_part_from_pages(pages=[], part_identity=PART_IDENTITY)


def test_no_measures_error_is_an_invalid_domain_value_error() -> None:
    assert issubclass(NoMeasuresToAssembleError, InvalidDomainValueError)


def tied_note(element_id: str) -> Note:
    return Note(
        element_id=element_id_from_text(element_id),
        pitch=MIDDLE_C,
        duration=QUARTER,
        tied_to_next=True,
        provenance=sample_provenance(),
    )


def measure_with_voices(*, element_id: str, voices: tuple[Voice, ...]) -> PageMeasure:
    return PageMeasure(
        element_id=element_id_from_text(element_id),
        voices=voices,
        provenance=sample_provenance(),
    )


def is_tied(event: Event) -> bool:
    return isinstance(event, Note) and event.tied_to_next


def test_drops_ties_at_the_end_of_a_page_followed_by_a_failed_page() -> None:
    first_measure = measure_with_voices(
        element_id="P1-pg1-m1",
        voices=(Voice(voice_number=1, events=(tied_note("P1-pg1-m1-v1-e1"),)),),
    )
    last_measure = measure_with_voices(
        element_id="P1-pg1-m2",
        voices=(
            Voice(
                voice_number=1,
                events=(tied_note("P1-pg1-m2-v1-e1"), tied_note("P1-pg1-m2-v1-e2")),
            ),
        ),
    )
    pages: list[TranscribedPage | FailedPage] = [
        TranscribedPage(page_number=1, measures=(first_measure, last_measure)),
        FailedPage(page_number=2, reason=PageFailureReason.INVALID_OUTPUT),
        transcribed_page(page_number=3, measure_count=1),
    ]

    measures = assembled_measures(pages)

    tie_flags = [is_tied(event) for event in measures[1].voices[0].events]
    assert tie_flags == [True, False]
    assert is_tied(measures[0].voices[0].events[0])
    untied_note = measures[1].voices[0].events[1]
    assert not isinstance(untied_note, Chord)
    assert untied_note.element_id == "P1-pg1-m2-v1-e2"
    assert untied_note.provenance == sample_provenance()


def test_drops_the_tie_of_a_voice_line_that_ends_before_the_last_measure() -> None:
    first_measure = measure_with_voices(
        element_id="P1-pg1-m1",
        voices=(
            Voice(voice_number=1, events=(tied_note("P1-pg1-m1-v1-e1"),)),
            Voice(voice_number=2, events=(tied_note("P1-pg1-m1-v2-e1"),)),
        ),
    )
    last_measure = measure_with_voices(
        element_id="P1-pg1-m2",
        voices=(
            Voice(voice_number=1, events=(tied_note("P1-pg1-m2-v1-e1"),)),
            Voice(voice_number=2, events=()),
        ),
    )
    pages: list[TranscribedPage | FailedPage] = [
        TranscribedPage(page_number=1, measures=(first_measure, last_measure)),
        FailedPage(page_number=2, reason=PageFailureReason.REFUSED),
    ]

    measures = assembled_measures(pages)

    voice_one_in_first_measure = measures[0].voices[0].events[0]
    voice_two_in_first_measure = measures[0].voices[1].events[0]
    voice_one_in_last_measure = measures[1].voices[0].events[0]
    assert is_tied(voice_one_in_first_measure)
    assert not is_tied(voice_two_in_first_measure)
    assert not is_tied(voice_one_in_last_measure)


def test_keeps_a_rest_at_the_end_of_a_page_followed_by_a_failed_page() -> None:
    last_measure = measure_with_voices(
        element_id="P1-pg1-m1",
        voices=(Voice(voice_number=1, events=(sample_rest("P1-pg1-m1-v1-e1"),)),),
    )
    pages: list[TranscribedPage | FailedPage] = [
        TranscribedPage(page_number=1, measures=(last_measure,)),
        FailedPage(page_number=2, reason=PageFailureReason.REFUSED),
    ]

    measures = assembled_measures(pages)

    assert measures[0].voices == last_measure.voices


def test_keeps_ties_when_only_a_later_page_failed() -> None:
    last_measure = measure_with_voices(
        element_id="P1-pg1-m1",
        voices=(Voice(voice_number=1, events=(tied_note("P1-pg1-m1-v1-e1"),)),),
    )
    pages: list[TranscribedPage | FailedPage] = [
        TranscribedPage(page_number=1, measures=(last_measure,)),
        transcribed_page(page_number=2, measure_count=1),
        FailedPage(page_number=3, reason=PageFailureReason.REFUSED),
    ]

    measures = assembled_measures(pages)

    assert is_tied(measures[0].voices[0].events[0])


def test_keeps_ties_on_a_page_after_a_failed_page() -> None:
    last_measure = measure_with_voices(
        element_id="P1-pg2-m1",
        voices=(Voice(voice_number=1, events=(tied_note("P1-pg2-m1-v1-e1"),)),),
    )
    pages: list[TranscribedPage | FailedPage] = [
        FailedPage(page_number=1, reason=PageFailureReason.REFUSED),
        TranscribedPage(page_number=2, measures=(last_measure,)),
    ]

    measures = assembled_measures(pages)

    assert is_tied(measures[0].voices[0].events[0])


def test_drops_the_ties_of_all_chord_notes_before_a_failed_page() -> None:
    lower_note = tied_note("P1-pg1-m1-v1-e1-n1")
    upper_note = tied_note("P1-pg1-m1-v1-e1-n2")
    chord = Chord(notes=(lower_note, upper_note))
    measure = measure_with_voices(
        element_id="P1-pg1-m1", voices=(Voice(voice_number=1, events=(chord,)),)
    )
    pages: list[TranscribedPage | FailedPage] = [
        TranscribedPage(page_number=1, measures=(measure,)),
        FailedPage(page_number=2, reason=PageFailureReason.INVALID_OUTPUT),
    ]

    measures = assembled_measures(pages)

    untied_notes = (
        replace(lower_note, tied_to_next=False),
        replace(upper_note, tied_to_next=False),
    )
    assert measures[0].voices[0].events == (Chord(notes=untied_notes),)


def test_copies_the_instrument_and_voice_line_types_of_the_part_identity() -> None:
    pages: list[TranscribedPage | FailedPage] = [transcribed_page(page_number=1, measure_count=1)]
    line_type = VoiceLineType(voice_number=1, voice_type=VoiceType.SOPRANO)
    singers = replace(PART_IDENTITY, voice_line_types=(line_type,))
    pianist = replace(PART_IDENTITY, instrument=Instrument.PIANO)

    singers_part = assemble_part_from_pages(pages=pages, part_identity=singers)
    piano_part = assemble_part_from_pages(pages=pages, part_identity=pianist)

    assert singers_part.voice_line_types == (line_type,)
    assert piano_part.instrument is Instrument.PIANO

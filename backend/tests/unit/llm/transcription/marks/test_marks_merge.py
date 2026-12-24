from app.domain.jobs.content_hash import (
    content_hash_of_bytes,
)
from app.llm.calls.client import (
    LlmProvider,
)
from app.llm.transcription.marks.marks_merge import (
    marked_output_of_notes_and_marks,
)
from app.llm.transcription.marks.marks_output_schema import (
    MarksPageOutput,
    marks_page_json_schema,
)
from app.llm.transcription.marks.marks_request import (
    notes_listing,
)
from app.llm.transcription.marks.marks_stored_results import (
    NotesOfPage,
    marks_cache_key,
)
from app.llm.transcription.notes.settings import (
    TranscriptionSettings,
)
from tests.unit.llm.survey.sample_outputs import JsonObject
from tests.unit.llm.transcription.sample_marked_outputs import sample_signs_output
from tests.unit.llm.transcription.sample_outputs import sample_rest_output, sample_staff_output
from tests.unit.llm.transcription.sample_voiced_outputs import (
    sample_one_note_voiced_page,
    sample_voice_output,
    sample_voiced_measure_output,
    sample_voiced_page_output,
    validated_voiced,
)
from tests.unit.llm.transcription.strict_mode import strict_mode_problems

SETTINGS = TranscriptionSettings(
    model="gpt-test",
    temperature=None,
    max_output_tokens=100,
    timeout_seconds=60,
    max_attempts=1,
    retry_base_delay_seconds=0,
)


def marks_of_one_measure(*, measure_number: int, voice_number: int) -> MarksPageOutput:
    measure: JsonObject = {
        "system_number": 1,
        "staff_number": 1,
        "measure_number": measure_number,
        "voices": [
            {
                "voice_number": voice_number,
                "marks": [{"event_number": 1, "mark": "staccato"}],
                "tuplets": [],
            }
        ],
        "repeat": {"starts_repeat": False, "ends_repeat": True, "ending_numbers": [1]},
        "signs": sample_signs_output(),
        "directions": [{"kind": "dynamic", "event_number": 1, "dynamic": "mf"}],
    }
    return MarksPageOutput.model_validate({"measures": [measure]})


def test_marks_are_put_on_the_measure_and_voice_they_name() -> None:
    notes = validated_voiced(sample_one_note_voiced_page())
    marks = marks_of_one_measure(measure_number=1, voice_number=1)

    merged = marked_output_of_notes_and_marks(notes=notes, marks=marks)

    measure = merged.staves[0].measures[0]
    assert [mark.mark for mark in measure.voices[0].marks] == ["staccato"]
    assert [direction.kind for direction in measure.directions] == ["dynamic"]


def test_marks_for_a_voice_or_measure_the_notes_do_not_have_are_dropped() -> None:
    notes = validated_voiced(sample_one_note_voiced_page())

    other_voice = marked_output_of_notes_and_marks(
        notes=notes, marks=marks_of_one_measure(measure_number=1, voice_number=2)
    )
    other_measure = marked_output_of_notes_and_marks(
        notes=notes, marks=marks_of_one_measure(measure_number=2, voice_number=1)
    )

    assert other_voice.staves[0].measures[0].voices[0].marks == ()
    assert other_measure.staves[0].measures[0].directions == ()


def test_the_listing_numbers_every_measure_and_event() -> None:
    notes = validated_voiced(sample_one_note_voiced_page())

    listing = notes_listing(notes)

    assert "system_number 1, staff_number 1" in listing
    assert "- measure_number 1: voice 1: 1 " in listing


def test_the_marks_schema_is_strict() -> None:
    assert strict_mode_problems(schema=dict(marks_page_json_schema())) == []


def test_the_listing_names_dots_chords_and_rests() -> None:
    dotted_rest = sample_rest_output() | {"dots": 1}
    measure = sample_voiced_measure_output(
        voices=[sample_voice_output(voice_number=1, events=[dotted_rest])]
    )
    notes = validated_voiced(sample_voiced_page_output(measures=[measure]))

    assert "1 rest dotted " in notes_listing(notes)


def test_changed_notes_change_the_key_of_the_marks() -> None:
    one_note = validated_voiced(sample_one_note_voiced_page())
    no_notes = validated_voiced(sample_voiced_page_output(measures=[]))

    keys = [
        marks_cache_key(
            page=NotesOfPage(image_hash=content_hash_of_bytes(b"page"), notes=notes),
            settings=SETTINGS,
            provider=LlmProvider.OPENAI,
        )
        for notes in (one_note, no_notes)
    ]

    assert keys[0] != keys[1]


def test_a_repeat_read_at_one_staff_holds_for_every_staff_of_the_system() -> None:
    measure = sample_voiced_measure_output(
        voices=[sample_voice_output(voice_number=1, events=[sample_rest_output()])]
    )
    staves = [
        sample_staff_output(system_number=1, staff_number=number, measures=[measure])
        for number in (1, 2)
    ]
    page = sample_voiced_page_output(measures=[])
    page["staves"] = [*staves]

    merged = marked_output_of_notes_and_marks(
        notes=validated_voiced(page),
        marks=marks_of_one_measure(measure_number=1, voice_number=1),
    )

    assert [staff.measures[0].repeat.ending_numbers for staff in merged.staves] == [(1,), (1,)]


def test_bar_line_signs_read_at_two_staves_are_combined_on_both() -> None:
    measure = sample_voiced_measure_output(
        voices=[sample_voice_output(voice_number=1, events=[sample_rest_output()])]
    )
    page = sample_voiced_page_output(measures=[])
    page["staves"] = [
        sample_staff_output(system_number=1, staff_number=number, measures=[measure])
        for number in (1, 2)
    ]
    read_signs = (
        sample_signs_output()
        | {"closing_bar_line": "double", "has_segno": True, "leaves_for_coda": True},
        sample_signs_output()
        | {
            "closing_bar_line": "final",
            "jump": "da_capo",
            "starts_coda": True,
            "ends_at_fine": True,
        },
    )
    marks = MarksPageOutput.model_validate(
        {
            "measures": [
                {
                    "system_number": 1,
                    "staff_number": number,
                    "measure_number": 1,
                    "voices": [],
                    "directions": [],
                    "repeat": {
                        "starts_repeat": False,
                        "ends_repeat": False,
                        "ending_numbers": [],
                    },
                    "signs": signs,
                }
                for number, signs in enumerate(read_signs, start=1)
            ]
        }
    )

    merged = marked_output_of_notes_and_marks(notes=validated_voiced(page), marks=marks)

    combined = sample_signs_output() | {
        "closing_bar_line": "final",
        "has_segno": True,
        "starts_coda": True,
        "leaves_for_coda": True,
        "ends_at_fine": True,
        "jump": "da_capo",
    }
    assert [staff.measures[0].signs.model_dump(mode="json") for staff in merged.staves] == [
        combined,
        combined,
    ]

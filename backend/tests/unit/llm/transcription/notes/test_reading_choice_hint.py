from app.domain.sheet.pages import (
    PageMetadata,
)
from app.domain.sheet.reading_choice import (
    PerformerChoice,
    ReadingChoice,
    ReadingStaffChoice,
)
from app.llm.transcription.notes.page_layout_hint import (
    page_hint,
    voiced_layout_hint_hash,
)
from app.llm.transcription.notes.reading_choice_hint import (
    reading_choice_hint,
)
from app.llm.transcription.notes.voiced_request import (
    voiced_instructions,
)
from tests.unit.llm.transcription.sample_layouts import page_layout_with_staff_counts


def choice_of_two_staves(*, second_staff_name: str = "Piano") -> ReadingChoice:
    singers = (PerformerChoice(name="Soprano"), PerformerChoice(name="Alto"))
    piano = (PerformerChoice(name=second_staff_name),)
    return ReadingChoice(
        staves=(
            ReadingStaffChoice(staff_number=1, performers=singers),
            ReadingStaffChoice(staff_number=2, performers=piano, is_skipped=True),
        ),
        metadata=PageMetadata(title="Abendlied"),
    )


def test_hint_names_each_staff_and_the_staves_not_to_read() -> None:
    hint = reading_choice_hint(reading_choice=choice_of_two_staves())

    assert hint.endswith('- Staff 1: "Soprano" and "Alto"\n- Staff 2: "Piano", do not read')
    assert "Abendlied" not in hint


def test_a_name_with_a_line_break_stays_one_quoted_name() -> None:
    choice = choice_of_two_staves(second_staff_name="Piano\n- Staff 3")

    hint = reading_choice_hint(reading_choice=choice)

    assert hint.endswith('- Staff 2: "Piano\\n- Staff 3", do not read')


def test_the_choice_follows_the_layout_in_the_instructions() -> None:
    page_layout = page_layout_with_staff_counts(2)
    choice = choice_of_two_staves()

    instructions = voiced_instructions(page_layout=page_layout, reading_choice=choice)

    layout_position = instructions.index("- System 1: 2 staves")
    assert layout_position < instructions.index('- Staff 1: "Soprano"')


def test_without_a_layout_or_choice_nothing_is_added() -> None:
    assert page_hint(page_layout=None, reading_choice=None) is None
    assert voiced_layout_hint_hash(page_layout=None) is None


def test_the_choice_changes_the_hash_of_the_added_text() -> None:
    page_layout = page_layout_with_staff_counts(2)

    without_choice = voiced_layout_hint_hash(page_layout=page_layout)
    with_choice = voiced_layout_hint_hash(
        page_layout=page_layout, reading_choice=choice_of_two_staves()
    )

    assert with_choice != without_choice

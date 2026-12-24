from uuid import UUID

from app.domain.jobs.job import (
    JobId,
)
from app.domain.score.basics.provenance import (
    BoundingBox,
)
from app.domain.sheet.layout import (
    BraceGroup,
    PageLayout,
    StaffLayout,
    SystemLayout,
)
from app.llm.calls.client import (
    PromptVersion,
)
from app.llm.calls.prompt_files import (
    load_prompt_instructions,
)
from app.llm.calls.sheet_budget import (
    InMemorySheetBudget,
)
from app.llm.transcription.notes.page_layout_hint import (
    LAYOUT_HINT_HEADING,
    voiced_layout_hint_hash,
)
from app.llm.transcription.notes.settings import (
    TranscriptionSettings,
)
from app.llm.transcription.notes.stage import (
    PageTranscriptionRequest,
)
from app.llm.transcription.notes.voiced_request import (
    VOICED_PROMPT_VERSION,
    voiced_llm_request_for_page,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    VOICED_SCHEMA_NAME,
    voiced_page_json_schema,
)

PROMPT = load_prompt_instructions(prompt_version=VOICED_PROMPT_VERSION)
PROMPT_WORDS = " ".join(PROMPT.split())


def braced_staff(staff_number: int) -> StaffLayout:
    top = 0.1 * staff_number
    return StaffLayout(
        staff_number=staff_number, box=BoundingBox(x0=0.1, y0=top, x1=0.9, y1=top + 0.05)
    )


def page_request(*, page_layout: PageLayout | None) -> PageTranscriptionRequest:
    return PageTranscriptionRequest(
        job_id=JobId(UUID("12345678-1234-5678-1234-567812345678")),
        page_number=1,
        page_image_png=b"page image png",
        settings=TranscriptionSettings(
            model="gpt-test",
            temperature=None,
            reasoning_effort=None,
            max_output_tokens=4000,
            timeout_seconds=60,
            max_attempts=3,
            retry_base_delay_seconds=0,
        ),
        budget=InMemorySheetBudget(token_limit=100_000, tokens_already_used=0),
        page_layout=page_layout,
    )


def test_request_carries_prompt_v4_and_schema_4() -> None:
    llm_request = voiced_llm_request_for_page(page_request=page_request(page_layout=None))

    assert llm_request.prompt_version == PromptVersion("transcription/v4")
    assert llm_request.output_schema_name == VOICED_SCHEMA_NAME
    assert llm_request.output_json_schema == voiced_page_json_schema()
    assert llm_request.instructions == PROMPT


def test_layout_hint_names_braced_staves() -> None:
    staves = tuple(braced_staff(number) for number in (1, 2, 3))
    brace_group = BraceGroup(first_staff_number=2, last_staff_number=3)
    system = SystemLayout(system_number=1, staves=staves, brace_groups=(brace_group,))

    llm_request = voiced_llm_request_for_page(
        page_request=page_request(page_layout=PageLayout(systems=(system,)))
    )

    expected_hint = (
        "## Layout of this page\n\n- System 1: 3 staves, staves 2 to 3 joined by a brace\n"
    )
    assert llm_request.instructions == f"{PROMPT}\n{expected_hint}"


def test_prompt_explains_stems_shared_notes_and_the_hint() -> None:
    heading_text = LAYOUT_HINT_HEADING.removeprefix("## ")

    assert f'"{heading_text}"' in PROMPT
    assert "the upper voice has its stems up, the lower voice has its stems down" in PROMPT_WORDS
    assert "One note head with two stems, one up and one down" in PROMPT_WORDS
    assert "two note heads on one stem" in PROMPT_WORDS


def test_without_systems_no_hint_is_sent_or_hashed() -> None:
    empty_layout = PageLayout(systems=())

    llm_request = voiced_llm_request_for_page(page_request=page_request(page_layout=empty_layout))

    assert llm_request.instructions == PROMPT
    assert voiced_layout_hint_hash(page_layout=empty_layout) is None


def test_hint_hash_changes_with_the_braces() -> None:
    staves = tuple(braced_staff(number) for number in (1, 2))
    brace_group = BraceGroup(first_staff_number=1, last_staff_number=2)
    braced = SystemLayout(system_number=1, staves=staves, brace_groups=(brace_group,))
    unbraced = SystemLayout(system_number=1, staves=staves)

    braced_hash = voiced_layout_hint_hash(page_layout=PageLayout(systems=(braced,)))
    unbraced_hash = voiced_layout_hint_hash(page_layout=PageLayout(systems=(unbraced,)))

    assert braced_hash != unbraced_hash

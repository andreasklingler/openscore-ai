from uuid import UUID

from app.domain.jobs import JobId
from app.domain.layout import PageLayout
from app.llm.client import ImageMediaType, PromptVersion, ReasoningEffort
from app.llm.prompt_files import load_prompt_instructions
from app.llm.transcription.multi_staff_output_schema import (
    MULTI_STAFF_SCHEMA_NAME,
    multi_staff_page_json_schema,
)
from app.llm.transcription.page_layout_hint import LAYOUT_HINT_HEADING
from app.llm.transcription.settings import TranscriptionSettings
from app.llm.transcription.sheet_budget import InMemorySheetBudget
from app.llm.transcription.stage import (
    MULTI_STAFF_PROMPT_VERSION,
    PageTranscriptionRequest,
    llm_request_for_page,
    multi_staff_llm_request_for_page,
)
from tests.unit.llm.transcription.sample_layouts import page_layout_with_staff_counts

PAGE_IMAGE_PNG = b"page image png"
PROMPT = load_prompt_instructions(prompt_version=MULTI_STAFF_PROMPT_VERSION)


def page_request(*, page_layout: PageLayout | None) -> PageTranscriptionRequest:
    return PageTranscriptionRequest(
        job_id=JobId(UUID("12345678-1234-5678-1234-567812345678")),
        page_number=2,
        page_image_png=PAGE_IMAGE_PNG,
        settings=TranscriptionSettings(
            model="gpt-test",
            temperature=0,
            reasoning_effort=ReasoningEffort.LOW,
            max_output_tokens=4000,
            timeout_seconds=60,
            max_attempts=3,
            retry_base_delay_seconds=0,
        ),
        budget=InMemorySheetBudget(token_limit=100_000, tokens_already_used=0),
        page_layout=page_layout,
    )


def test_request_carries_prompt_v3_schema_image_and_settings() -> None:
    llm_request = multi_staff_llm_request_for_page(page_request=page_request(page_layout=None))

    assert llm_request.prompt_version == PromptVersion("transcription/v3")
    assert llm_request.output_schema_name == MULTI_STAFF_SCHEMA_NAME
    assert llm_request.output_json_schema == multi_staff_page_json_schema()
    assert llm_request.page_image.media_type is ImageMediaType.PNG
    assert llm_request.page_image.data == PAGE_IMAGE_PNG
    assert llm_request.model == "gpt-test"
    assert llm_request.temperature == 0
    assert llm_request.reasoning_effort is ReasoningEffort.LOW
    assert llm_request.max_output_tokens == 4000
    assert llm_request.timeout_seconds == 60


def test_layout_follows_the_prompt() -> None:
    page_layout = page_layout_with_staff_counts(4, 4)

    llm_request = multi_staff_llm_request_for_page(
        page_request=page_request(page_layout=page_layout)
    )

    expected_hint = "## Layout of this page\n\n- System 1: 4 staves\n- System 2: 4 staves\n"
    assert llm_request.instructions == f"{PROMPT}\n{expected_hint}"


def test_without_a_layout_only_the_prompt_is_sent() -> None:
    llm_request = multi_staff_llm_request_for_page(page_request=page_request(page_layout=None))

    assert llm_request.instructions == PROMPT


def test_prompt_names_the_heading_of_the_hint() -> None:
    heading_text = LAYOUT_HINT_HEADING.removeprefix("## ")

    assert f'"{heading_text}"' in PROMPT


def test_live_single_staff_request_ignores_the_layout() -> None:
    request_without_layout = page_request(page_layout=None)
    request_with_layout = page_request(page_layout=page_layout_with_staff_counts(4))

    assert llm_request_for_page(page_request=request_with_layout) == llm_request_for_page(
        page_request=request_without_layout
    )

from app.domain.jobs.content_hash import (
    ContentHash,
)
from app.domain.jobs.stored_transcriptions import (
    TranscriptionCacheKey,
)
from app.domain.sheet.layout import (
    PageLayout,
)
from app.llm.calls.client import (
    LlmProvider,
    ReasoningEffort,
)
from app.llm.transcription.notes.page_layout_hint import (
    voiced_layout_hint_hash,
)
from app.llm.transcription.notes.settings import (
    TranscriptionSettings,
)
from app.llm.transcription.notes.stored_results import (
    PageImageWithLayout,
    multi_staff_cache_key,
)
from tests.unit.llm.transcription.sample_layouts import page_layout_with_staff_counts

IMAGE_HASH = ContentHash(sha256_hex="c" * 64)
SETTINGS = TranscriptionSettings(
    model="gpt-test",
    temperature=None,
    reasoning_effort=ReasoningEffort.LOW,
    max_output_tokens=4000,
    timeout_seconds=60,
    max_attempts=3,
    retry_base_delay_seconds=0,
)


def cache_key_with_layout(page_layout: PageLayout | None) -> TranscriptionCacheKey:
    return multi_staff_cache_key(
        page=PageImageWithLayout(image_hash=IMAGE_HASH, page_layout=page_layout),
        settings=SETTINGS,
        provider=LlmProvider.OPENAI,
    )


def test_key_holds_image_settings_prompt_schema_and_layout_hint() -> None:
    page_layout = page_layout_with_staff_counts(4, 4)

    assert cache_key_with_layout(page_layout) == TranscriptionCacheKey(
        image_hash=IMAGE_HASH,
        provider="openai",
        model="gpt-test",
        temperature=None,
        prompt_version="transcription/v4",
        schema_version=4,
        reasoning_effort="low",
        layout_hint_hash=voiced_layout_hint_hash(page_layout=page_layout),
    )


def test_changed_layout_gives_another_key() -> None:
    key_of_four_staves = cache_key_with_layout(page_layout_with_staff_counts(4, 4))
    key_of_uneven_staves = cache_key_with_layout(page_layout_with_staff_counts(4, 3))

    assert key_of_four_staves != key_of_uneven_staves


def test_key_without_a_layout_has_no_layout_hint() -> None:
    assert cache_key_with_layout(None).layout_hint_hash is None

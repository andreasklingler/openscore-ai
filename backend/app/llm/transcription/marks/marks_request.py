"""Build the AI call that adds the marks to a page's notes.

The prompt is marks/v3, or marks/v4 for short answers.

The call gets the page image and a list of the notes already read, so it only has to say where
the marks are.
"""

from app.domain.sheet.reading_choice import ReadingChoice
from app.llm.calls.client import ImageMediaType, LlmImage, LlmRequest, PromptVersion
from app.llm.calls.prompt_files import load_prompt_instructions
from app.llm.transcription.marks.marks_output_schema import (
    MARKS_SCHEMA_NAME,
    MARKS_SCHEMA_VERSION,
    marks_page_json_schema,
)
from app.llm.transcription.marks.short_marks_schema import (
    SHORT_MARKS_SCHEMA_NAME,
    SHORT_MARKS_SCHEMA_VERSION,
    short_marks_page_json_schema,
)
from app.llm.transcription.notes.page_request import PageTranscriptionRequest
from app.llm.transcription.notes.settings import TranscriptionSettings
from app.llm.transcription.notes.voiced_request import voiced_prompt_version
from app.llm.transcription.schemas.output_schema import NoteOutput, RestOutput
from app.llm.transcription.schemas.voiced_output_schema import (
    ChordOutput,
    VoicedEventOutput,
    VoicedMeasureOutput,
    VoicedPageOutput,
)

MARKS_PROMPT_VERSION = PromptVersion("marks/v3")
SHORT_MARKS_PROMPT_VERSION = PromptVersion("marks/v4")
"""The prompt for the short answer format; it goes with marks schema version 4."""
NOTES_HEADING = "## Notes read on this page"


def prompt_version_with_marks(
    *, reading_choice: ReadingChoice | None, settings: TranscriptionSettings
) -> PromptVersion:
    """Name the prompts of a reading with marks: the one for the notes and the one for marks."""
    notes_version = voiced_prompt_version(reading_choice=reading_choice, settings=settings)
    return PromptVersion(f"{notes_version}+{marks_prompt_version(settings)}")


def marks_prompt_version(settings: TranscriptionSettings) -> PromptVersion:
    """Name the marks prompt of a reading with these settings."""
    return SHORT_MARKS_PROMPT_VERSION if settings.short_marks_and_lyrics else MARKS_PROMPT_VERSION


def marks_schema_version(settings: TranscriptionSettings) -> int:
    """The version of the marks schema a reading with these settings is asked with."""
    return SHORT_MARKS_SCHEMA_VERSION if settings.short_marks_and_lyrics else MARKS_SCHEMA_VERSION


def marks_llm_request_for_page(
    *, page_request: PageTranscriptionRequest, notes: VoicedPageOutput
) -> LlmRequest:
    """Build the request from the prompt, the notes, the schema and the settings."""
    settings = page_request.settings
    prompt_version = marks_prompt_version(settings)
    prompt = load_prompt_instructions(prompt_version=prompt_version)
    schema_name, schema = MARKS_SCHEMA_NAME, marks_page_json_schema()
    if settings.short_marks_and_lyrics:
        schema_name, schema = SHORT_MARKS_SCHEMA_NAME, short_marks_page_json_schema()
    return LlmRequest(
        model=settings.model,
        temperature=settings.temperature,
        reasoning_effort=settings.reasoning_effort,
        prompt_version=prompt_version,
        instructions=f"{prompt}\n{notes_listing(notes)}\n",
        page_image=LlmImage(media_type=ImageMediaType.PNG, data=page_request.page_image_png),
        output_schema_name=schema_name,
        output_json_schema=schema,
        max_output_tokens=settings.max_output_tokens,
        timeout_seconds=settings.timeout_seconds,
    )


def notes_listing(notes: VoicedPageOutput) -> str:
    """List every measure of every staff with its events, numbered as the answer names them."""
    lines = [NOTES_HEADING]
    for staff in notes.staves:
        lines.append(f"\nsystem_number {staff.system_number}, staff_number {staff.staff_number}")
        lines.extend(
            f"- measure_number {number}: {_measure_text(measure)}"
            for number, measure in enumerate(staff.measures, start=1)
        )
    return "\n".join(lines)


def _measure_text(measure: VoicedMeasureOutput) -> str:
    if not measure.voices:
        return "empty"
    voice_texts = [
        f"voice {voice.voice_number}: "
        + ", ".join(
            f"{number} {_event_text(event)}" for number, event in enumerate(voice.events, start=1)
        )
        for voice in measure.voices
    ]
    return " | ".join(voice_texts)


def _event_text(event: VoicedEventOutput) -> str:
    match event:
        case NoteOutput():
            return f"{event.pitch} {_length_text(event)}"
        case RestOutput():
            return f"rest {_length_text(event)}"
        case ChordOutput():
            pitches = " ".join(note.pitch for note in event.notes)
            return f"chord {pitches} {_length_text(event)}"


def _length_text(event: VoicedEventOutput) -> str:
    """The note value with its dots, so the model does not take a lengthening dot for staccato."""
    return f"{'dotted ' * event.dots}{event.note_value}"

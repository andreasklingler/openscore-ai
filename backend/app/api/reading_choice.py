"""Confirm step routes: what the sheet survey found, and the user's answer to it."""

import re
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.api.jobs import (
    JobResponse,
    job_response_from_job_with_pages,
)
from app.core.config import (
    ModelPrice,
)
from app.domain.jobs.job import (
    JobId,
)
from app.domain.parts.sheet_description import (
    staff_numbers_joined_to_staff_above,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.instruments.instrument_names import (
    instrument_key_of_performer,
)
from app.domain.score.instruments.instrument_transposition import (
    InstrumentKey,
)
from app.domain.score.instruments.voice_type import (
    VoiceType,
)
from app.domain.shared.errors import (
    ErrorCode,
    OpenScoreError,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.domain.sheet.pages import (
    PageMetadata,
)
from app.domain.sheet.reading_choice import (
    PerformerChoice,
    ReadingChoice,
    ReadingStaffChoice,
)
from app.domain.sheet.sheet_survey import (
    ALLOWED_PERFORMERS_PER_STAFF,
    LyricsLanguage,
    PerformerKind,
    SurveyStaff,
)
from app.domain.sheet.staff_layout_choice import (
    StaffSharing,
)
from app.services.jobs.job_service import (
    JobService,
)
from app.services.survey.reading_choice_service import (
    ReadingChoiceService,
    SurveyedSheet,
)

SURVEY_PATH = "/api/v1/jobs/{job_id}/survey"
READING_CHOICE_PATH = "/api/v1/jobs/{job_id}/reading-choice"
# Limits on what a user may type; a sheet has far fewer staves and shorter names.
MAXIMUM_STAVES = 60
MAXIMUM_PERFORMERS_PER_STAFF = max(ALLOWED_PERFORMERS_PER_STAFF)
MAXIMUM_NAME_LENGTH = 100
MAXIMUM_METADATA_LENGTH = 300
# Characters XML 1.0 forbids; the texts end up in the exported MusicXML.
CHARACTERS_FORBIDDEN_IN_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
FORBIDDEN_CHARACTER_MESSAGE = "A name or text holds a character that cannot be used."


class SurveyPerformerResponse(BaseModel):
    """Who the survey found on a staff."""

    model_config = ConfigDict(frozen=True)

    performer_kind: PerformerKind
    voice_type: VoiceType | None
    instrument: Instrument | None
    instrument_key: InstrumentKey | None = None
    """The key the staff's printed label names, for an instrument."""


class SurveyStaffResponse(BaseModel):
    """One staff of the sheet's first system, as the survey saw it."""

    model_config = ConfigDict(frozen=True)

    staff_number: int
    printed_label: str | None
    performers: list[SurveyPerformerResponse]
    confidence: float
    is_joined_to_staff_above: bool
    """Whether it looks like one instrument with the staff above."""


class SurveyResponse(BaseModel):
    """What the first look at the sheet found, to pre-fill the confirm step."""

    model_config = ConfigDict(frozen=True)

    page_number: int
    title: str | None
    composer: str | None
    date_text: str | None
    has_lyrics: bool
    lyrics_language: LyricsLanguage | None
    staves: list[SurveyStaffResponse]


class PerformerChoiceRequest(BaseModel):
    """Who sings or plays a staff: a part name with its voice or instrument."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: Annotated[str, Field(min_length=1, max_length=MAXIMUM_NAME_LENGTH)]
    voice_type: VoiceType | None = None
    instrument: Instrument | None = None
    instrument_key: InstrumentKey | None = None


class StaffChoiceRequest(BaseModel):
    """The user's answer for one staff."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    staff_number: int
    performers: Annotated[
        list[PerformerChoiceRequest],
        Field(min_length=1, max_length=MAXIMUM_PERFORMERS_PER_STAFF),
    ]
    sharing: StaffSharing | None = None
    is_skipped: bool = False
    is_joined_to_staff_above: bool | None = None


class ReadingChoiceRequest(BaseModel):
    """The user's answers: every staff from the top, the metadata and the lyrics language."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    staves: Annotated[list[StaffChoiceRequest], Field(min_length=1, max_length=MAXIMUM_STAVES)]
    title: Annotated[str | None, Field(max_length=MAXIMUM_METADATA_LENGTH)] = None
    composer: Annotated[str | None, Field(max_length=MAXIMUM_METADATA_LENGTH)] = None
    date_text: Annotated[str | None, Field(max_length=MAXIMUM_METADATA_LENGTH)] = None
    lyrics_language: LyricsLanguage | None = None


class InvalidReadingChoiceError(OpenScoreError):
    """The answers do not fit together, e.g. every staff is skipped."""

    error_code = ErrorCode.INVALID_REQUEST
    http_status = HTTPStatus.UNPROCESSABLE_ENTITY


def reading_choice_from_request(request: ReadingChoiceRequest) -> ReadingChoice:
    """Turn the request into the domain choice; blank metadata counts as none.

    Raises:
        InvalidReadingChoiceError: If the answers break a rule of `ReadingChoice`.
    """
    try:
        return ReadingChoice(
            staves=tuple(_staff_choice(staff) for staff in request.staves),
            metadata=PageMetadata(
                title=_clean_text(request.title),
                composer=_clean_text(request.composer),
                date_text=_clean_text(request.date_text),
            ),
            lyrics_language=request.lyrics_language,
        )
    except InvalidDomainValueError as error:
        # The domain messages name fields and numbers only, never sheet contents.
        raise InvalidReadingChoiceError(message=str(error)) from error


def _staff_choice(staff: StaffChoiceRequest) -> ReadingStaffChoice:
    return ReadingStaffChoice(
        staff_number=staff.staff_number,
        performers=tuple(
            PerformerChoice(
                name=_clean_text(performer.name) or "",
                voice_type=performer.voice_type,
                instrument=performer.instrument,
                instrument_key=performer.instrument_key,
            )
            for performer in staff.performers
        ),
        sharing=staff.sharing,
        is_skipped=staff.is_skipped,
        is_joined_to_staff_above=staff.is_joined_to_staff_above,
    )


def _clean_text(text: str | None) -> str | None:
    """Trim the text; None for a blank one.

    Raises:
        InvalidReadingChoiceError: If the trimmed text holds a character XML forbids.
    """
    stripped = None if text is None else text.strip()
    if stripped and CHARACTERS_FORBIDDEN_IN_XML.search(stripped):
        raise InvalidReadingChoiceError(message=FORBIDDEN_CHARACTER_MESSAGE)
    return stripped or None


def survey_response_from_surveyed_sheet(sheet: SurveyedSheet) -> SurveyResponse:
    """Describe the survey for the confirm screen."""
    survey = sheet.survey
    joined_staff_numbers = staff_numbers_joined_to_staff_above(survey=survey)
    return SurveyResponse(
        page_number=sheet.page_number,
        title=survey.metadata.title,
        composer=survey.metadata.composer,
        date_text=survey.metadata.date_text,
        has_lyrics=survey.features.has_lyrics,
        lyrics_language=survey.features.lyrics_language,
        staves=[
            _staff_response(
                staff=staff,
                is_joined_to_staff_above=staff.staff_number in joined_staff_numbers,
            )
            for staff in survey.staves
        ],
    )


def _staff_response(*, staff: SurveyStaff, is_joined_to_staff_above: bool) -> SurveyStaffResponse:
    return SurveyStaffResponse(
        staff_number=staff.staff_number,
        printed_label=staff.printed_label,
        performers=[
            SurveyPerformerResponse(
                performer_kind=performer.performer_kind,
                voice_type=performer.voice_type,
                instrument=performer.instrument,
                instrument_key=instrument_key_of_performer(
                    performer.instrument, printed_label=staff.printed_label
                ),
            )
            for performer in staff.performers
        ],
        confidence=staff.confidence,
        is_joined_to_staff_above=is_joined_to_staff_above,
    )


def create_reading_choice_router(
    *,
    reading_choice_service: ReadingChoiceService,
    job_service: JobService,
    model_prices: dict[str, ModelPrice],
) -> APIRouter:
    """Build the confirm step routes.

    Args:
        reading_choice_service: Reads the survey and stores the choice.
        job_service: Reads the job to answer a stored choice with.
        model_prices: For the AI cost in the job answer.
    """
    router = APIRouter(tags=["reading choice"])

    def get_survey(job_id: UUID) -> SurveyResponse:
        """What the first look at the sheet found."""
        sheet = reading_choice_service.get_survey(JobId(job_id))
        return survey_response_from_surveyed_sheet(sheet)

    def confirm_reading_choice(job_id: UUID, request: ReadingChoiceRequest) -> JobResponse:
        """Store the user's answers; a waiting job is then read with them."""
        choice = reading_choice_from_request(request)
        reading_choice_service.confirm(job_id=JobId(job_id), choice=choice)
        job_with_pages = job_service.get_job_with_pages(JobId(job_id))
        return job_response_from_job_with_pages(
            job_with_pages=job_with_pages, model_prices=model_prices
        )

    router.add_api_route(
        path=SURVEY_PATH, endpoint=get_survey, methods=["GET"], response_model=SurveyResponse
    )
    router.add_api_route(
        path=READING_CHOICE_PATH,
        endpoint=confirm_reading_choice,
        methods=["POST"],
        response_model=JobResponse,
    )
    return router

"""Playback route: what a job's score sounds like, for listening in the browser."""

from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from app.api.uploads.export import Semitones
from app.domain.jobs.job import JobId
from app.domain.jobs.playback import Playback, PlayedLine, PlayedMeasure, PlayedNote
from app.services.export.export_service import ExportService

PLAYBACK_PATH = "/api/v1/jobs/{job_id}/playback"
QUARTERS_PER_WHOLE_NOTE = 4


class PlayedNoteResponse(BaseModel):
    """One sounding note; times in quarter notes from the start of the piece."""

    model_config = ConfigDict(frozen=True)

    element_ids: list[str]
    start: float
    length: float
    midi_pitch: int
    velocity: int


class PlayedLineResponse(BaseModel):
    """The notes of one voice line of a part."""

    model_config = ConfigDict(frozen=True)

    part_id: str
    part_name: str
    voice_number: int
    notes: list[PlayedNoteResponse]


class PlayedMeasureResponse(BaseModel):
    """One playing of a written measure; times in quarter notes from the start of the piece."""

    model_config = ConfigDict(frozen=True)

    measure_index: int
    start: float
    length: float


class PlaybackResponse(BaseModel):
    """A piece as it is played."""

    model_config = ConfigDict(frozen=True)

    quarter_notes_per_minute: int
    lines: list[PlayedLineResponse]
    measures: list[PlayedMeasureResponse]
    measure_element_ids: list[list[str]]


def playback_response_from_playback(playback: Playback) -> PlaybackResponse:
    """Turn whole notes into quarter notes, the unit of the tempo."""
    return PlaybackResponse(
        quarter_notes_per_minute=playback.quarter_notes_per_minute,
        lines=[_line_response(line) for line in playback.lines],
        measures=[_measure_response(measure) for measure in playback.measures],
        measure_element_ids=[list(element_ids) for element_ids in playback.measure_element_ids],
    )


def _line_response(line: PlayedLine) -> PlayedLineResponse:
    return PlayedLineResponse(
        part_id=line.part_id,
        part_name=line.part_name,
        voice_number=line.voice_number,
        notes=[_note_response(note) for note in line.notes],
    )


def _note_response(note: PlayedNote) -> PlayedNoteResponse:
    return PlayedNoteResponse(
        element_ids=list(note.element_ids),
        start=float(note.start * QUARTERS_PER_WHOLE_NOTE),
        length=float(note.length * QUARTERS_PER_WHOLE_NOTE),
        midi_pitch=note.midi_pitch,
        velocity=note.velocity,
    )


def _measure_response(measure: PlayedMeasure) -> PlayedMeasureResponse:
    return PlayedMeasureResponse(
        measure_index=measure.measure_index,
        start=float(measure.start * QUARTERS_PER_WHOLE_NOTE),
        length=float(measure.length * QUARTERS_PER_WHOLE_NOTE),
    )


def create_playback_router(export_service: ExportService) -> APIRouter:
    """Build the playback route around `export_service`.

    The route is a plain function, so FastAPI runs it in its thread pool: it reads the
    database, which blocks.
    """
    router = APIRouter(tags=["playback"])

    def get_playback(job_id: UUID, semitones: Semitones = 0) -> PlaybackResponse:
        """What the job's last score version sounds like.

        Answers 409 `job_state_conflict` unless the job is `ready_for_review`.
        """
        playback = export_service.playback_of_job(job_id=JobId(job_id), semitones=semitones)
        return playback_response_from_playback(playback)

    router.add_api_route(
        path=PLAYBACK_PATH,
        endpoint=get_playback,
        methods=["GET"],
        response_model=PlaybackResponse,
    )
    return router

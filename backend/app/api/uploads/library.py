"""Library routes: list the pieces, and change what a piece is called and tagged."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.domain.jobs.job import JobId
from app.domain.library.piece import Piece, PieceLabels, PieceTexts
from app.domain.score.basics.instrument import Instrument
from app.domain.score.instruments.voice_type import VoiceType
from app.services.library.library_service import LibraryService

LIBRARY_PATH = "/api/v1/library"
PIECE_LABELS_PATH = "/api/v1/jobs/{job_id}/piece-labels"
MAXIMUM_TEXT_LENGTH = 200
MAXIMUM_TAG_LENGTH = 30
MAXIMUM_TAG_COUNT = 10

EnteredText = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=MAXIMUM_TEXT_LENGTH)
]
Tag = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAXIMUM_TAG_LENGTH)
]


class PieceResponse(BaseModel):
    """A piece of the library; a text is null where neither the sheet nor the user gives it."""

    model_config = ConfigDict(frozen=True)

    job_id: UUID
    title: str | None
    composer: str | None
    first_words: str | None
    voice_types: list[VoiceType]
    instruments: list[Instrument]
    tags: list[str]


class LibraryResponse(BaseModel):
    """All pieces, newest first."""

    model_config = ConfigDict(frozen=True)

    pieces: list[PieceResponse]


class PieceLabelsRequest(BaseModel):
    """What the user wrote about a piece. An empty text goes back to what the sheet says."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    title: EnteredText
    composer: EnteredText
    first_words: EnteredText
    tags: Annotated[list[Tag], Field(max_length=MAXIMUM_TAG_COUNT)]


def _piece_response(piece: Piece) -> PieceResponse:
    return PieceResponse(
        job_id=piece.job_id,
        title=piece.texts.title,
        composer=piece.texts.composer,
        first_words=piece.texts.first_words,
        voice_types=list(piece.voice_types),
        instruments=list(piece.instruments),
        tags=list(piece.tags),
    )


def _labels_from_request(request: PieceLabelsRequest) -> PieceLabels:
    texts = PieceTexts(
        title=request.title or None,
        composer=request.composer or None,
        first_words=request.first_words or None,
    )
    return PieceLabels(texts=texts, tags=tuple(dict.fromkeys(request.tags)))


def create_library_router(library_service: LibraryService) -> APIRouter:
    """Build the library routes around `library_service`.

    The routes are plain functions, so FastAPI runs the database work in its thread pool.
    """
    router = APIRouter(tags=["library"])

    def list_pieces() -> LibraryResponse:
        """List every piece with its title, composer, first words, voices and tags."""
        pieces = library_service.list_pieces()
        return LibraryResponse(pieces=[_piece_response(piece) for piece in pieces])

    def save_piece_labels(job_id: UUID, request: PieceLabelsRequest) -> PieceResponse:
        """Change a piece's title, composer, first words and tags."""
        piece = library_service.save_piece_labels(
            job_id=JobId(job_id), entered=_labels_from_request(request)
        )
        return _piece_response(piece)

    router.add_api_route(
        path=LIBRARY_PATH, endpoint=list_pieces, methods=["GET"], response_model=LibraryResponse
    )
    router.add_api_route(
        path=PIECE_LABELS_PATH,
        endpoint=save_piece_labels,
        methods=["PUT"],
        response_model=PieceResponse,
    )
    return router

"""A piece as the library shows it: what its score says, and what the user changed or added."""

from dataclasses import dataclass

from app.domain.jobs.job import JobId
from app.domain.score.basics.instrument import Instrument
from app.domain.score.instruments.voice_type import VoiceType


@dataclass(frozen=True, slots=True, kw_only=True)
class PieceTexts:
    """The texts a piece is found by; each `None` where it is not known.

    Attributes:
        title: The piece's title.
        composer: The composer.
        first_words: The words the singing starts with.
    """

    title: str | None = None
    composer: str | None = None
    first_words: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoreSummary:
    """What a score says about the piece.

    Attributes:
        texts: Title and composer as on the sheet, first words from the lyrics.
        voice_types: The choir voices, from soprano to bass, each once.
        instruments: The instruments in score order, each once.
    """

    texts: PieceTexts = PieceTexts()
    voice_types: tuple[VoiceType, ...] = ()
    instruments: tuple[Instrument, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class PieceLabels:
    """What the user wrote about a piece.

    Attributes:
        texts: The texts that replace the sheet's ones; `None` keeps the sheet's.
        tags: The user's own tags.
    """

    texts: PieceTexts = PieceTexts()
    tags: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Piece:
    """One piece of the library.

    Attributes:
        job_id: The job that read the piece.
        texts: The user's texts where given, else the score's.
        voice_types: The choir voices of the score.
        instruments: The instruments of the score.
        tags: The user's own tags.
    """

    job_id: JobId
    texts: PieceTexts
    voice_types: tuple[VoiceType, ...]
    instruments: tuple[Instrument, ...]
    tags: tuple[str, ...]


def piece_of(*, job_id: JobId, summary: ScoreSummary, labels: PieceLabels) -> Piece:
    """Put what the user wrote over what the score says."""
    texts = PieceTexts(
        title=labels.texts.title or summary.texts.title,
        composer=labels.texts.composer or summary.texts.composer,
        first_words=labels.texts.first_words or summary.texts.first_words,
    )
    return Piece(
        job_id=job_id,
        texts=texts,
        voice_types=summary.voice_types,
        instruments=summary.instruments,
        tags=labels.tags,
    )


def texts_differing_from_score(*, entered: PieceTexts, of_score: PieceTexts) -> PieceTexts:
    """The texts to keep: an entry that repeats the score is dropped, so it follows the score."""
    return PieceTexts(
        title=_text_unless_same(entered=entered.title, of_score=of_score.title),
        composer=_text_unless_same(entered=entered.composer, of_score=of_score.composer),
        first_words=_text_unless_same(entered=entered.first_words, of_score=of_score.first_words),
    )


def _text_unless_same(*, entered: str | None, of_score: str | None) -> str | None:
    if entered == of_score:
        return None
    return entered

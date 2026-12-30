"""The score under the title and composer the user gave the piece in the library."""

from dataclasses import replace

from app.domain.library.piece import PieceTexts
from app.domain.score.model.score import Score


def renames_score(texts: PieceTexts) -> bool:
    """Whether the user's texts change what a downloaded file says."""
    return texts.title is not None or texts.composer is not None


def score_with_texts(*, score: Score, texts: PieceTexts) -> Score:
    """Put the user's title and composer over the score's; `None` keeps the score's."""
    return replace(
        score, title=texts.title or score.title, composer=texts.composer or score.composer
    )

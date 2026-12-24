"""The protocol every review layer implements: rule checks now, AI review layers later.

A new layer is one new module with a class that has a `name` and an async `run`. Nothing else
changes: the review service runs a list of layers and merges their issues. Rule check layers are
pure and live in `domain/review/`; AI layers (e.g. harmony across parts) call the AI and live in
`llm/review/`, with their own input and output models and versioned prompts.
"""

from typing import Protocol

from app.domain.review.model.issues import (
    ReviewIssue,
)
from app.domain.score.model.score import (
    Score,
)


class ReviewLayer(Protocol):
    """Finds doubtful places in a score. A layer never changes the score.

    `run` is async for every layer, because AI layers wait on the network.

    `run` gets only the score. Everything else a layer needs for one review run (settings, the
    numbers of failed pages, a token budget, the job id for logging) goes into its constructor,
    so the review service builds its layers per review run. The protocol then stays the same
    when a layer needs more input.
    """

    @property
    def name(self) -> str:
        """A short, stable name of the layer, e.g. `rule_checks`, for logs and metrics."""
        ...

    async def run(self, score: Score) -> tuple[ReviewIssue, ...]:
        """Review the score and return the issues found, in any order.

        Args:
            score: The score to review. A layer builds the views it needs (effective signatures,
                timed events, slices across parts) from it.

        Returns:
            The issues this layer found; empty if it found none.
        """
        ...

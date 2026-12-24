"""Shows how a review layer plugs in: any class with a `name` and an async `run` fits."""

import asyncio
from dataclasses import dataclass

from app.domain.review.model.issue_id import (
    issue_id_for_element,
)
from app.domain.review.model.issues import (
    IssueLevel,
    ReviewIssue,
)
from app.domain.review.model.review_layer import (
    ReviewLayer,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from tests.unit.domain.sample_elements import sample_measure


class PartNameLayer:
    """A tiny layer that flags parts without a name, standing in for rule checks or AI layers."""

    @property
    def name(self) -> str:
        return "part_names"

    async def run(self, score: Score) -> tuple[ReviewIssue, ...]:
        issues: list[ReviewIssue] = []
        for part in score.parts:
            if part.name == "":
                issue_id = issue_id_for_element(
                    check_name="unnamed_part", target_id=part.element_id, finding_key="name"
                )
                issue = ReviewIssue(
                    issue_id=issue_id,
                    check_name="unnamed_part",
                    level=IssueLevel.PART,
                    target_id=part.element_id,
                    message="This part has no name.",
                )
                issues.append(issue)
        return tuple(issues)


@dataclass(frozen=True, slots=True, kw_only=True)
class NoIssuesLayer:
    """A layer whose name is a dataclass field and whose per-run input comes in the constructor."""

    name: str = "no_issues"
    failed_page_numbers: tuple[int, ...] = ()

    async def run(self, score: Score) -> tuple[ReviewIssue, ...]:
        return ()


def run_all_layers(*, layers: tuple[ReviewLayer, ...], score: Score) -> tuple[ReviewIssue, ...]:
    """How a caller sees layers: only through the protocol."""

    async def run_layers() -> tuple[ReviewIssue, ...]:
        issues_per_layer = await asyncio.gather(*(layer.run(score) for layer in layers))
        return tuple(issue for issues in issues_per_layer for issue in issues)

    return asyncio.run(run_layers())


def test_a_class_with_name_and_async_run_is_a_review_layer() -> None:
    measure = sample_measure(element_id="P1-pg1-m1", index=0)
    unnamed_part = Part(element_id=ElementId("P1"), name="", measures=(measure,))
    score = Score(parts=(unnamed_part,))
    layers: tuple[ReviewLayer, ...] = (PartNameLayer(), NoIssuesLayer(failed_page_numbers=(2,)))

    issues = run_all_layers(layers=layers, score=score)

    assert [issue.issue_id for issue in issues] == ["unnamed_part:P1:name"]
    assert [layer.name for layer in layers] == ["part_names", "no_issues"]

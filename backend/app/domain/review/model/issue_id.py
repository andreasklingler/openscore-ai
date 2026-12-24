"""Stable ids for review issues.

An issue id is built from what the issue is about, never from a counter, so the same finding on
the same element gets the same id after every re-check. A stored decision finds its issue again
by this id.

Check names are one namespace shared by every review layer, so a later AI layer starts its check
names with its own prefix (e.g. `ai_harmony_`) to stay apart from the rule checks.
"""

import re
from dataclasses import dataclass
from typing import NewType

from app.domain.score.basics.element_id import (
    ElementId,
    require_valid_element_id,
)
from app.domain.score.basics.provenance import (
    FIRST_PAGE_NUMBER,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
)

IssueId = NewType("IssueId", str)
"""Id of an issue: check name, subject and finding key, e.g. `tie_target:P1-pg1-m2-v1-e3:tie`."""

ISSUE_ID_SEPARATOR = ":"
"""Separates the three parts of an issue id. Element ids never contain it."""

ISSUE_ID_PART_COUNT = 3

WHOLE_SCORE_SUBJECT = "whole score"
"""The subject of a score issue. The space keeps it apart from every element id."""

# A check name is lower snake case, e.g. `measure_duration`.
_CHECK_NAME_PATTERN = re.compile(r"[a-z][a-z0-9_]*")


@dataclass(frozen=True, slots=True, kw_only=True)
class IssueIdParts:
    """The three parts an issue id is built from."""

    check_name: str
    subject: str
    finding_key: str


def parts_of_issue_id(issue_id: IssueId) -> IssueIdParts:
    """Take an issue id apart again.

    Raises:
        InvalidDomainValueError: If the id does not have three parts.
    """
    parts = issue_id.split(ISSUE_ID_SEPARATOR)
    if len(parts) != ISSUE_ID_PART_COUNT:
        message = f"an issue id has {ISSUE_ID_PART_COUNT} parts, got {issue_id!r}"
        raise InvalidDomainValueError(message)
    check_name, subject, finding_key = parts
    return IssueIdParts(check_name=check_name, subject=subject, finding_key=finding_key)


def is_issue_of_check(*, issue_id: IssueId, check_name: str) -> bool:
    """Whether the check raised the issue."""
    return issue_id.startswith(f"{check_name}{ISSUE_ID_SEPARATOR}")


def issue_id_for_element(*, check_name: str, target_id: ElementId, finding_key: str) -> IssueId:
    """Return the id of an issue about one element: a note, rest, measure or part.

    Args:
        check_name: The check that found the issue, in lower snake case.
        target_id: The element the issue is about.
        finding_key: Tells apart several findings of one check on one element, e.g. `tie`.

    Returns:
        The issue id, e.g. `tie_target:P1-pg1-m2-v1-e3:tie`.

    Raises:
        InvalidDomainValueError: If a part is malformed.
    """
    require_valid_element_id(target_id)
    return _issue_id_from_parts(check_name=check_name, subject=target_id, finding_key=finding_key)


def issue_id_for_page(*, check_name: str, page_number: int, finding_key: str) -> IssueId:
    """Return the id of an issue about a whole page, e.g. one that could not be read.

    Args:
        check_name: The check that found the issue, in lower snake case.
        page_number: The page the issue is about, counted from 1.
        finding_key: Tells apart several findings of one check on one page.

    Returns:
        The issue id, e.g. `transcription_failed:page 3:3`.

    Raises:
        InvalidDomainValueError: If a part is malformed.
    """
    return _issue_id_from_parts(
        check_name=check_name, subject=page_subject(page_number), finding_key=finding_key
    )


def page_subject(page_number: int) -> str:
    """Return the subject part of a page issue's id, e.g. `page 3`.

    The space keeps it apart from every element id.

    Args:
        page_number: The page, counted from 1.

    Returns:
        The subject text.

    Raises:
        InvalidDomainValueError: If the page number is below 1.
    """
    require_at_least(field_name="page_number", value=page_number, minimum=FIRST_PAGE_NUMBER)
    return f"page {page_number}"


def require_valid_check_name(check_name: str) -> None:
    """Check that a check name is lower snake case, e.g. `measure_duration`.

    Args:
        check_name: The name to check.

    Raises:
        InvalidDomainValueError: If the name is not lower snake case.
    """
    if _CHECK_NAME_PATTERN.fullmatch(check_name) is None:
        message = f"a check name must be lower snake case, got {check_name!r}"
        raise InvalidDomainValueError(message)


def require_valid_finding_key(finding_key: str) -> None:
    """Check that a finding key is non-empty and does not contain the separator.

    Args:
        finding_key: The key to check.

    Raises:
        InvalidDomainValueError: If the key is empty or contains `:`.
    """
    if finding_key == "" or ISSUE_ID_SEPARATOR in finding_key:
        message = f"a finding key must be non-empty and contain no ':', got {finding_key!r}"
        raise InvalidDomainValueError(message)


def issue_id_for_score(*, check_name: str, finding_key: str) -> IssueId:
    """Return the id of an issue about the whole score, e.g. parts that don't fit together.

    Args:
        check_name: The check that found the issue, in lower snake case.
        finding_key: Tells apart several findings of one check on the score.

    Returns:
        The issue id, e.g. `part_lengths:whole score:measures`.

    Raises:
        InvalidDomainValueError: If a part is malformed.
    """
    return _issue_id_from_parts(
        check_name=check_name, subject=WHOLE_SCORE_SUBJECT, finding_key=finding_key
    )


def _issue_id_from_parts(*, check_name: str, subject: str, finding_key: str) -> IssueId:
    """Check the check name and finding key, then join the three parts."""
    require_valid_check_name(check_name)
    require_valid_finding_key(finding_key)
    issue_id_parts = (check_name, subject, finding_key)
    return IssueId(ISSUE_ID_SEPARATOR.join(issue_id_parts))

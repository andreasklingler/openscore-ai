"""Stable ids for review issues.

An issue id is built from what the issue is about, never from a counter, so the same finding on
the same element gets the same id after every re-check. A stored decision finds its issue again
by this id.
"""

import re
from typing import NewType

from app.domain.score.element_id import ElementId, require_valid_element_id
from app.domain.score.provenance import FIRST_PAGE_NUMBER
from app.domain.validation import InvalidDomainValueError, require_at_least

IssueId = NewType("IssueId", str)
"""Id of an issue: check name, subject and finding key, e.g. `tie_target:P1-pg1-m2-v1-e3:tie`."""

ISSUE_ID_SEPARATOR = ":"
"""Separates the three parts of an issue id. Element ids never contain it."""

WHOLE_SCORE_SUBJECT = "whole score"
"""The subject of a score issue. The space keeps it apart from every element id."""

# A check name is lower snake case, e.g. `measure_duration`.
_CHECK_NAME_PATTERN = re.compile(r"[a-z][a-z0-9_]*")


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
    require_at_least(field_name="page_number", value=page_number, minimum=FIRST_PAGE_NUMBER)
    page_subject = f"page {page_number}"
    return _issue_id_from_parts(
        check_name=check_name, subject=page_subject, finding_key=finding_key
    )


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
    if _CHECK_NAME_PATTERN.fullmatch(check_name) is None:
        message = f"a check name must be lower snake case, got {check_name!r}"
        raise InvalidDomainValueError(message)
    if finding_key == "" or ISSUE_ID_SEPARATOR in finding_key:
        message = f"a finding key must be non-empty and contain no ':', got {finding_key!r}"
        raise InvalidDomainValueError(message)
    issue_id_parts = (check_name, subject, finding_key)
    return IssueId(ISSUE_ID_SEPARATOR.join(issue_id_parts))

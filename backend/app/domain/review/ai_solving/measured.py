"""Hold the AI's answers about a pitch against the note head measured on the page.

The measurement is done in code, so it can fail in other ways than the AI does:

- Where it and another part agree on a pitch and no part backs the AI's, their pitch wins.
- A difference to a part sheet is changed silently only if the measurement says the same. The
  sheet and the judgement are both the AI's reading, so alone they are one source.
"""

from dataclasses import dataclass, replace

from app.domain.review.ai_solving.proof import HarmonyProof
from app.domain.review.ai_solving.resolutions import Certainty, Resolution
from app.domain.review.model.edits.note_edit_types import ReplaceEvent
from app.domain.review.model.issues.issue_id import parts_of_issue_id
from app.domain.review.model.issues.review_issue import PITCH_DOUBT_CHECK_NAMES, ReviewIssue
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.provenance import NoteReading


@dataclass(frozen=True, slots=True, kw_only=True)
class _Measurement:
    """What the page says about one note whose head is not where it was read.

    Attributes:
        read: The note as read.
        edit: The change to the measured pitch.
        measured: The note with the measured pitch.
    """

    read: NoteReading
    edit: ReplaceEvent
    measured: NoteReading


@dataclass(frozen=True, slots=True, kw_only=True)
class PageEvidence:
    """What speaks for a pitch besides the AI.

    Attributes:
        issues: The note head check's issues about the score the AI was asked about.
        read_notes: That score's notes by element id.
        other_parts: Looks pitches up in that score's other parts.
    """

    issues: tuple[ReviewIssue, ...]
    read_notes: dict[ElementId, NoteReading]
    other_parts: HarmonyProof


def resolutions_checked_against_page(
    *, resolutions: tuple[Resolution, ...], evidence: PageEvidence
) -> tuple[Resolution, ...]:
    """Correct the answers the page outweighs, and hold back unconfirmed sheet changes."""
    measurements = _measurements(evidence)
    checked: list[Resolution] = []
    for resolution in resolutions:
        measurement = measurements.get(resolution.element_id)
        checked.append(_checked(resolution=resolution, measurement=measurement, evidence=evidence))
    return tuple(checked)


def _checked(
    *, resolution: Resolution, measurement: _Measurement | None, evidence: PageEvidence
) -> Resolution:
    if measurement is not None and _is_outweighed(
        resolution=resolution, measurement=measurement, evidence=evidence
    ):
        return replace(
            resolution,
            edits=(measurement.edit,),
            certainty=Certainty.SURE,
            is_left_to_user=False,
            is_measured=True,
        )
    if _is_unconfirmed_sheet_change(resolution=resolution, measurement=measurement):
        return _held_back(resolution)
    return resolution


def _is_outweighed(
    *, resolution: Resolution, measurement: _Measurement, evidence: PageEvidence
) -> bool:
    """Whether the AI wants another pitch than the measured one that only the AI backs.

    Only an answer about a note's pitch can be outweighed: the measurement says nothing about
    a tie or a duration, so it must not close such a doubt.
    """
    if not _is_about_pitch(resolution):
        return False
    ai_note = _note_after(resolution=resolution, read=measurement.read)
    if ai_note is None:
        return False
    is_same_pitch = ai_note.pitch == measurement.measured.pitch
    if is_same_pitch:
        return False
    is_ai_pitch_backed = evidence.other_parts.is_pitch_heard_elsewhere(
        element_id=measurement.edit.element_id, pitch=ai_note.pitch
    )
    return not is_ai_pitch_backed and evidence.other_parts.is_heard_elsewhere(measurement.edit)


def _is_about_pitch(resolution: Resolution) -> bool:
    """A pitch doubt of a check, or a harmony finding, which has no issue."""
    if resolution.issue_id is None:
        return True
    return parts_of_issue_id(resolution.issue_id).check_name in PITCH_DOUBT_CHECK_NAMES


def _note_after(*, resolution: Resolution, read: NoteReading) -> NoteReading | None:
    """The note as the AI would have it; None if its answer is about more than the pitch."""
    if not resolution.edits:
        return read
    edit = resolution.edits[0]
    if not isinstance(edit, ReplaceEvent) or not isinstance(edit.replacement, NoteReading):
        return None
    changes_only_pitch = replace(edit.replacement, pitch=read.pitch) == read
    return edit.replacement if len(resolution.edits) == 1 and changes_only_pitch else None


def _is_unconfirmed_sheet_change(
    *, resolution: Resolution, measurement: _Measurement | None
) -> bool:
    """A sheet change the app would make although the page was not measured to say the same."""
    if not _is_silent_sheet_change(resolution):
        return False
    return measurement is None or resolution.edits != (measurement.edit,)


def _is_silent_sheet_change(resolution: Resolution) -> bool:
    is_sheet_answer = resolution.sheet_source_number is not None
    is_change = bool(resolution.edits)
    return is_sheet_answer and is_change and not resolution.is_left_to_user


def _held_back(resolution: Resolution) -> Resolution:
    """Make the change a case.

    An answer to a review issue leaves that issue to the user. One without an issue, from the
    second round, is marked likely, so that `HarmonyProof.is_proven` makes it a suggestion.
    """
    if resolution.issue_id is None:
        return replace(resolution, certainty=Certainty.LIKELY)
    return replace(resolution, is_left_to_user=True)


def _measurements(evidence: PageEvidence) -> dict[ElementId, _Measurement]:
    measurements: dict[ElementId, _Measurement] = {}
    offered_edits = (fix.edits[0] for issue in evidence.issues for fix in issue.offered_fixes())
    for edit in offered_edits:
        if isinstance(edit, ReplaceEvent) and isinstance(edit.replacement, NoteReading):
            measurements[edit.element_id] = _Measurement(
                read=evidence.read_notes[edit.element_id], edit=edit, measured=edit.replacement
            )
    return measurements

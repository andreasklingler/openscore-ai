"""Hold the AI's answers about a pitch against the note head measured on the page.

The measurement is done in code, so it can fail in other ways than the AI does:

- Where it and another part agree on a pitch and no part backs the AI's, their pitch wins.
- A difference to a part sheet is changed silently only if the measurement says the same. The
  sheet and the judgement are both the AI's reading, so alone they are one source.
"""

from dataclasses import dataclass, replace

from app.domain.review.ai_solving.proof import HarmonyProof
from app.domain.review.ai_solving.resolutions import Certainty, Resolution
from app.domain.review.model.edits import ReplaceEvent
from app.domain.review.model.issues import ReviewIssue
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
        return replace(resolution, is_left_to_user=True)
    return resolution


def _is_outweighed(
    *, resolution: Resolution, measurement: _Measurement, evidence: PageEvidence
) -> bool:
    """Whether the AI wants another pitch than the measured one that only the AI backs."""
    ai_note = _note_after(resolution=resolution, read=measurement.read)
    if ai_note is None:
        return False
    is_another_pitch = ai_note.pitch != measurement.measured.pitch
    if not is_another_pitch:
        return False
    element_id = measurement.edit.element_id
    is_ai_pitch_backed = evidence.other_parts.is_pitch_heard_elsewhere(
        element_id=element_id, pitch=ai_note.pitch
    )
    return not is_ai_pitch_backed and evidence.other_parts.is_heard_elsewhere(measurement.edit)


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
    """A sheet change the app would make although the page was not measured to say the same.

    Answers without a review issue need their proof where they are applied.
    """
    is_sheet_answer = resolution.sheet_source_number is not None
    is_about_review_issue = resolution.issue_id is not None
    is_silent_change = bool(resolution.edits) and not resolution.is_left_to_user
    if not (is_sheet_answer and is_about_review_issue and is_silent_change):
        return False
    return measurement is None or resolution.edits != (measurement.edit,)


def _measurements(evidence: PageEvidence) -> dict[ElementId, _Measurement]:
    measurements: dict[ElementId, _Measurement] = {}
    for issue in evidence.issues:
        for fix in issue.offered_fixes():
            edit = fix.edits[0]
            if isinstance(edit, ReplaceEvent) and isinstance(edit.replacement, NoteReading):
                measurements[edit.element_id] = _Measurement(
                    read=evidence.read_notes[edit.element_id],
                    edit=edit,
                    measured=edit.replacement,
                )
    return measurements

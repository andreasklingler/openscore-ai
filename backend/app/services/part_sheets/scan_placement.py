"""Put an added scan into the score, where the user confirmed it goes, and take it out again.

A scan is stored and read like a part sheet. Adding it saves the merged score as the next
version and makes the scan's pages further pages of the job, so notes can be shown on them.
"""

import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.job import JobId, PageStatus
from app.domain.jobs.part_sheet import (
    PartSheet,
    PartSheetKey,
    PartSheetNotReadError,
    ScanPlacementConflictError,
)
from app.domain.jobs.score_versions import (
    SavedScoreVersion,
    ScoreChangeCause,
    ScoreVersion,
    ScoreVersionConflictError,
)
from app.domain.placement.merging import MergeRequest, PagePlacement, merged_score
from app.domain.placement.removal import ScoresAroundMerge, score_without_scan
from app.domain.placement.suggestion import ScanSuggestion, suggest_placement
from app.domain.review.model.records.recorded_decisions import voices_corrected_by_user
from app.domain.score.model.score import Score
from app.services.common.musicxml_cache import accepted_decisions_of
from app.services.review.note_corrections import take_write_lock
from app.storage.repositories.job_repository import JobRepository
from app.storage.repositories.page_repository import PageKey, PageRepository, PreparedPage
from app.storage.repositories.part_sheet_repository import PartSheetRepository
from app.storage.repositories.review_decision_repository import ReviewDecisionRepository
from app.storage.repositories.score_version_repository import ScoreVersionRepository

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class SuggestedPlacement:
    """What an added scan probably is, seen against one score version."""

    score_version: ScoreVersion
    score_bar_count: int
    can_be_added: bool
    """Whether the scan has every part of the score."""
    suggestion: ScanSuggestion


@dataclass(frozen=True, slots=True, kw_only=True)
class ScanAddition:
    """The pages the user wants in the score, seen on a score version."""

    key: PartSheetKey
    seen_score_version: ScoreVersion
    placements: tuple[PagePlacement, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class ScanRemoval:
    """Take a scan out of the score, seen on a score version."""

    key: PartSheetKey
    seen_score_version: ScoreVersion


class ScanPlacementService:
    """Suggests where an added scan goes, adds it to the score and removes it."""

    def __init__(self, *, session_factory: sessionmaker[Session]) -> None:
        """Use `session_factory` for the database."""
        self._session_factory = session_factory

    def suggest(self, key: PartSheetKey) -> SuggestedPlacement:
        """What each page of the read scan probably is.

        Raises:
            PartSheetNotFoundError: If the job has no such scan.
            PartSheetNotReadError: If the scan was not read.
            ScoreVersionNotFoundError: If the job has no score yet.
        """
        with self._session_factory() as session:
            scan_score = _read_score(session=session, key=key)
            current = ScoreVersionRepository(session=session).get_current_version(key.job_id)
        suggestion = suggest_placement(score=current.score, scan_score=scan_score)
        return SuggestedPlacement(
            score_version=current.version,
            score_bar_count=len(current.score.parts[0].measures),
            can_be_added=len(suggestion.part_matches) == len(current.score.parts),
            suggestion=suggestion,
        )

    def add(self, addition: ScanAddition) -> None:
        """Save the score with the scan's pages at their places.

        Raises:
            JobStateConflictError: If the job is not `ready_for_review`.
            PartSheetNotFoundError: If the job has no such scan.
            PartSheetNotReadError: If the scan was not read.
            ScanPlacementConflictError: If the scan is in the score or checks a part of it.
            ScoreVersionConflictError: If the score changed in the meantime.
            MergePlacementError: If the places do not fit the score or the scan.
        """
        key = addition.key
        with self._session_factory() as session:
            take_write_lock(session=session, job_id=key.job_id)
            _require_addable(PartSheetRepository(session=session).get_part_sheet(key))
            current = _require_seen_version(
                session=session, job_id=key.job_id, seen=addition.seen_score_version
            )
            job_page_count = len(PageRepository(session=session).list_pages(key.job_id))
            decisions = ReviewDecisionRepository(session=session).list_decisions(key.job_id)
            request = MergeRequest(
                scan_score=_read_score(session=session, key=key),
                placements=addition.placements,
                job_page_count=job_page_count,
                corrected_voice_ids=voices_corrected_by_user(accepted_decisions_of(decisions)),
            )
            merged = merged_score(score=current.score, request=request)
            saved_version = _save_scan_version(session=session, current=current, score=merged)
            _append_pages(session=session, key=key, job_page_count=job_page_count)
            PartSheetRepository(session=session).set_merged_version(
                key=key, merged_version=saved_version
            )
            session.commit()
        logger.info("Job %s scan %d was added to the score", key.job_id, key.source_number)

    def remove(self, removal: ScanRemoval) -> None:
        """Save the score without the scan; what changed since it was added stays.

        Only the scan added last can be taken out, so an earlier one cannot come back.

        Raises:
            JobStateConflictError: If the job is not `ready_for_review`.
            PartSheetNotFoundError: If the job has no such scan.
            ScanPlacementConflictError: If the scan is not in the score or a later one is.
            ScoreVersionConflictError: If the score changed in the meantime.
        """
        key = removal.key
        with self._session_factory() as session:
            take_write_lock(session=session, job_id=key.job_id)
            merged_version = _require_added_last(session=session, key=key)
            current = _require_seen_version(
                session=session, job_id=key.job_id, seen=removal.seen_score_version
            )
            versions = ScoreVersionRepository(session=session)
            # No later scan is in the score, so the version before needs nothing taken out.
            before = versions.get_version(
                job_id=key.job_id, version=ScoreVersion(merged_version - 1)
            )
            after = versions.get_version(job_id=key.job_id, version=merged_version)
            restored = score_without_scan(
                ScoresAroundMerge(current=current.score, before=before.score, after=after.score)
            )
            _save_scan_version(session=session, current=current, score=restored)
            PartSheetRepository(session=session).set_merged_version(key=key, merged_version=None)
            session.commit()
        logger.info("Job %s scan %d was taken out of the score", key.job_id, key.source_number)


def _read_score(*, session: Session, key: PartSheetKey) -> Score:
    scan_score = PartSheetRepository(session=session).get_read_score(key)
    if scan_score is None:
        raise PartSheetNotReadError(message="The scan was not read yet.")
    return scan_score


def _require_addable(part_sheet: PartSheet) -> None:
    """A scan is added once, and not while it checks a part."""
    if part_sheet.merged_version is not None:
        raise ScanPlacementConflictError(message="The scan is in the score already.")
    if part_sheet.matched_part_id is not None:
        message = "The scan checks a part of the score. Take that back before adding it."
        raise ScanPlacementConflictError(message=message)


def _require_added_last(*, session: Session, key: PartSheetKey) -> ScoreVersion:
    """The version that added the scan, refused if another scan was added after it."""
    repository = PartSheetRepository(session=session)
    merged_version = repository.get_part_sheet(key).merged_version
    if merged_version is None:
        raise ScanPlacementConflictError(message="The scan is not in the score.")
    for other in repository.list_part_sheets(key.job_id):
        is_added_later = other.merged_version is not None and other.merged_version > merged_version
        if is_added_later:
            message = f"Take out {other.upload_file_name} first, which was added after this one."
            raise ScanPlacementConflictError(message=message)
    return merged_version


def _require_seen_version(
    *, session: Session, job_id: JobId, seen: ScoreVersion
) -> SavedScoreVersion:
    current = ScoreVersionRepository(session=session).get_current_version(job_id)
    if current.version != seen:
        message = "The score changed in the meantime."
        raise ScoreVersionConflictError(message=message)
    return current


def _save_scan_version(
    *, session: Session, current: SavedScoreVersion, score: Score
) -> ScoreVersion:
    versions = ScoreVersionRepository(session=session)
    saved = versions.save_next_version(
        job_id=current.job_id, score=score, based_on_version=current.version
    )
    versions.record_cause(saved=saved, cause=ScoreChangeCause.SCAN)
    return saved.version


def _append_pages(*, session: Session, key: PartSheetKey, job_page_count: int) -> None:
    """The scan's pages follow the job's pages, read like them.

    A scan added a second time gets further pages again: kept bars may point at the first.
    """
    image_hashes = PartSheetRepository(session=session).list_page_image_hashes(key)
    pages = PageRepository(session=session)
    for page_number, image_sha256 in enumerate(image_hashes, start=job_page_count + 1):
        page = PageKey(job_id=key.job_id, page_number=page_number)
        pages.save_prepared_page(PreparedPage(page=page, image_sha256=image_sha256))
        pages.set_page_status(page=page, status=PageStatus.OK)
    JobRepository(session=session).set_page_count(
        job_id=key.job_id, page_count=job_page_count + len(image_hashes)
    )

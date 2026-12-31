"""SQLAlchemy table models. Only `app.storage` uses them; repositories return domain types."""

from datetime import UTC, datetime
from enum import Enum as PythonEnum
from enum import StrEnum
from typing import override
from uuid import UUID

from sqlalchemy import (
    DateTime,
    Dialect,
    Enum,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    Uuid,
    false,
    text,
    true,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.domain.jobs.job import (
    UPLOAD_FILE_NAME_MAX_LENGTH,
    JobFailureReason,
    JobState,
    PageFailureReason,
    PageStatus,
)
from app.domain.jobs.part_sheet import PartSheetCheckState, PartSheetState
from app.domain.jobs.score_versions import ScoreChangeCause
from app.domain.jobs.writer import WRITER_NAME_MAX_LENGTH
from app.domain.review.model.records.decisions import DecisionKind

SHA256_HEX_LENGTH = 64
PROVIDER_NAME_MAX_LENGTH = 50
MODEL_NAME_MAX_LENGTH = 200
PROMPT_VERSION_MAX_LENGTH = 200
REASONING_EFFORT_MAX_LENGTH = 20


class UtcDateTime(TypeDecorator[datetime]):
    """A timestamp stored in UTC and read back as an aware `datetime`.

    SQLite drops the time zone, so values are converted to UTC on the way in and marked as
    UTC on the way out.
    """

    impl = DateTime
    cache_ok = True

    @override
    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """Convert an aware `datetime` to naive UTC before it is stored."""
        del dialect  # the same conversion for every database
        if value is None:
            return None
        if value.tzinfo is None:
            message = "timestamps must carry a time zone"
            raise ValueError(message)
        return value.astimezone(UTC).replace(tzinfo=None)

    @override
    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """Mark a stored naive UTC `datetime` as UTC."""
        del dialect  # the same conversion for every database
        if value is None:
            return None
        return value.replace(tzinfo=UTC)


def _member_values(enum_class: type[PythonEnum]) -> list[str]:
    """The stored strings of an enum: its values, not its member names."""
    return [str(member.value) for member in enum_class]


def _stored_as_value(enum_class: type[StrEnum]) -> Enum:
    """Column type that stores a `StrEnum` member by its value (`ready_for_review`)."""
    return Enum(
        enum_class,
        native_enum=False,
        create_constraint=True,
        values_callable=_member_values,
        validate_strings=True,
    )


class TableBase(DeclarativeBase):
    """Base class of all table models."""


class JobRow(TableBase):
    """A row of `jobs`, see `app.domain.jobs.job.Job`.

    `part_assignment_json` is the JSON of
    `app.storage.formats.stored_part_assignment.StoredPartAssignment`,
    NULL until the job's first score
    is saved. It is not part of `Job`, so it is loaded only when asked for.

    `survey_key` names the job's row in `stored_surveys`, NULL for a job without a survey; it
    too is loaded only when asked for.

    `last_source_number` is the highest source number the job has given to a part sheet, so a
    removed sheet's number is never used again.
    """

    __tablename__ = "jobs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    upload_file_name: Mapped[str] = mapped_column(String(UPLOAD_FILE_NAME_MAX_LENGTH))
    pdf_sha256: Mapped[str] = mapped_column(String(SHA256_HEX_LENGTH))
    state: Mapped[JobState] = mapped_column(_stored_as_value(JobState))
    failure_reason: Mapped[JobFailureReason | None] = mapped_column(
        _stored_as_value(JobFailureReason)
    )
    page_count: Mapped[int | None]
    tokens_used: Mapped[int]
    recovery_count: Mapped[int] = mapped_column(server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, index=True)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime)
    coloured_note_count: Mapped[int | None]
    part_assignment_json: Mapped[str | None] = mapped_column(Text, deferred=True)
    survey_key: Mapped[str | None] = mapped_column(Text, deferred=True)
    check_parts_first: Mapped[bool] = mapped_column(server_default=false(), deferred=True)
    last_source_number: Mapped[int] = mapped_column(server_default=text("1"), deferred=True)
    writer: Mapped[str | None] = mapped_column(String(WRITER_NAME_MAX_LENGTH), deferred=True)
    checks_writer_habits: Mapped[bool] = mapped_column(server_default=true(), deferred=True)
    read_overnight: Mapped[bool] = mapped_column(server_default=false(), deferred=True)
    overnight_recovery_count: Mapped[int] = mapped_column(server_default=text("0"), deferred=True)


class PartSheetRow(TableBase):
    """A row of `part_sheets`, see `app.domain.jobs.part_sheet.PartSheet`.

    `stored_score_json` is the JSON of `app.storage.formats.stored_score.StoredScore`
    with what was read
    from the sheet, NULL until it was read. It is loaded only when asked for.
    """

    __tablename__ = "part_sheets"

    job_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("jobs.id"), primary_key=True)
    source_number: Mapped[int] = mapped_column(primary_key=True)
    upload_file_name: Mapped[str] = mapped_column(String(UPLOAD_FILE_NAME_MAX_LENGTH))
    pdf_sha256: Mapped[str] = mapped_column(String(SHA256_HEX_LENGTH))
    state: Mapped[PartSheetState] = mapped_column(_stored_as_value(PartSheetState))
    failure_reason: Mapped[JobFailureReason | None] = mapped_column(
        _stored_as_value(JobFailureReason)
    )
    page_count: Mapped[int | None]
    matched_part_id: Mapped[str | None] = mapped_column(Text)
    recovery_count: Mapped[int] = mapped_column(server_default=text("0"))
    stored_score_json: Mapped[str | None] = mapped_column(Text, deferred=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime)
    check_state: Mapped[PartSheetCheckState | None] = mapped_column(
        _stored_as_value(PartSheetCheckState)
    )
    merged_version: Mapped[int | None]


class PartSheetPageRow(TableBase):
    """A row of `part_sheet_pages`: the stored image of one page of a part sheet."""

    __tablename__ = "part_sheet_pages"

    job_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("jobs.id"), primary_key=True)
    source_number: Mapped[int] = mapped_column(primary_key=True)
    page_number: Mapped[int] = mapped_column(primary_key=True)
    image_sha256: Mapped[str] = mapped_column(String(SHA256_HEX_LENGTH))

    __table_args__ = (
        ForeignKeyConstraint(
            ["job_id", "source_number"], ["part_sheets.job_id", "part_sheets.source_number"]
        ),
    )


class ReadingChoiceRow(TableBase):
    """A row of `reading_choices`, see `app.domain.sheet.reading_choice.ReadingChoice`.

    `stored_choice_json` is the JSON of
    `app.storage.formats.stored_reading_choice.StoredReadingChoice`.
    """

    __tablename__ = "reading_choices"

    job_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("jobs.id"), primary_key=True)
    stored_choice_json: Mapped[str] = mapped_column(Text)


class PieceLabelRow(TableBase):
    """A row of `piece_labels`: the texts the user wrote over those of a job's score."""

    __tablename__ = "piece_labels"

    job_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("jobs.id"), primary_key=True)
    title: Mapped[str | None] = mapped_column(Text)
    composer: Mapped[str | None] = mapped_column(Text)
    first_words: Mapped[str | None] = mapped_column(Text)


class PieceTagRow(TableBase):
    """A row of `piece_tags`: one of the user's tags on a piece, at its place in the list."""

    __tablename__ = "piece_tags"

    job_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("jobs.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    tag: Mapped[str] = mapped_column(Text)


class PageRow(TableBase):
    """A row of `pages`, see `app.domain.jobs.job.JobPage`. Unique per job and page number.

    `page_layout_json` is the JSON of `app.storage.formats.stored_page_layout.StoredPageLayout`,
    NULL
    until the page's layout is stored. It is not part of `JobPage`, so it is loaded only when
    asked for, not every time the pages are listed.
    """

    __tablename__ = "pages"

    job_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("jobs.id"), primary_key=True)
    page_number: Mapped[int] = mapped_column(primary_key=True)
    image_sha256: Mapped[str] = mapped_column(String(SHA256_HEX_LENGTH))
    status: Mapped[PageStatus] = mapped_column(_stored_as_value(PageStatus))
    failure_reason: Mapped[PageFailureReason | None] = mapped_column(
        _stored_as_value(PageFailureReason)
    )
    retry_recovery_count: Mapped[int] = mapped_column(server_default=text("0"))
    page_layout_json: Mapped[str | None] = mapped_column(Text, deferred=True)


class JobAiUsageRow(TableBase):
    """A row of `job_ai_usage`, see `app.domain.jobs.ai_usage.ModelTokenUsage`.

    One row holds one job and model.
    """

    __tablename__ = "job_ai_usage"

    job_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("jobs.id"), primary_key=True)
    model: Mapped[str] = mapped_column(String(MODEL_NAME_MAX_LENGTH), primary_key=True)
    input_tokens: Mapped[int]
    output_tokens: Mapped[int]


class JobAiResolutionsRow(TableBase):
    """A row of `job_ai_resolutions`: what the AI settled when the job's sheet was read."""

    __tablename__ = "job_ai_resolutions"

    job_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("jobs.id"), primary_key=True)
    resolutions_json: Mapped[str] = mapped_column(Text)


class ScoreProposalRow(TableBase):
    """A row of `score_proposals`, see `app.domain.proposals.proposal.StoredProposal`."""

    __tablename__ = "score_proposals"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("jobs.id"), index=True)
    voice_id: Mapped[str] = mapped_column(Text)
    edits_json: Mapped[str] = mapped_column(Text)
    certainty: Mapped[str] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(String(SHA256_HEX_LENGTH))
    state: Mapped[str] = mapped_column(Text)


class ScoreVersionRow(TableBase):
    """A row of `score_versions`, see `app.domain.jobs.score_versions.SavedScoreVersion`.

    Job and version together are the primary key, so a second save of the same version fails
    and two saves racing for the next version cannot both win. `stored_score_json` is the JSON
    of `app.storage.formats.stored_score.StoredScore`, a `Text` column read back through Pydantic.
    `score_format_version` copies the JSON's `format_version` so old rows can be found with a
    query; when reading, the version inside the JSON is the one that counts.
    """

    __tablename__ = "score_versions"

    job_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("jobs.id"), primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    score_format_version: Mapped[int]
    stored_score_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    cause: Mapped[ScoreChangeCause | None] = mapped_column(_stored_as_value(ScoreChangeCause))


class StoredTranscriptionRow(TableBase):
    """A row of `stored_transcriptions`.

    The record is `app.domain.jobs.stored_transcriptions.TranscriptionRecord`.

    `cache_key` is the canonical text of all key columns and the primary key, so one key holds
    one answer. The key parts are also kept as columns, so rows can be read and queried. The
    key is one text column rather than a unique constraint over the parts, because databases
    treat NULLs as distinct in unique constraints, and the temperature can be NULL.
    `output_json` is the AI output as JSON text; only the transcription stage parses it.
    """

    __tablename__ = "stored_transcriptions"

    cache_key: Mapped[str] = mapped_column(Text, primary_key=True)
    image_sha256: Mapped[str] = mapped_column(String(SHA256_HEX_LENGTH))
    provider: Mapped[str] = mapped_column(String(PROVIDER_NAME_MAX_LENGTH))
    model: Mapped[str] = mapped_column(String(MODEL_NAME_MAX_LENGTH))
    temperature: Mapped[float | None] = mapped_column(Float)
    prompt_version: Mapped[str] = mapped_column(String(PROMPT_VERSION_MAX_LENGTH))
    schema_version: Mapped[int]
    reasoning_effort: Mapped[str | None] = mapped_column(String(REASONING_EFFORT_MAX_LENGTH))
    layout_hint_sha256: Mapped[str | None] = mapped_column(String(SHA256_HEX_LENGTH))
    output_json: Mapped[str] = mapped_column(Text)
    called_at: Mapped[datetime] = mapped_column(UtcDateTime)
    input_tokens: Mapped[int]
    output_tokens: Mapped[int]
    # NULL for answers stored before durations were recorded (migration 0009).
    call_duration_seconds: Mapped[float | None] = mapped_column(Float)


class StoredSurveyRow(TableBase):
    """A row of `stored_surveys`, see `app.domain.jobs.stored_surveys.SurveyRecord`.

    `survey_key` is the canonical text of all key columns and the primary key, for the same
    reasons as in `StoredTranscriptionRow`. `output_json` is the AI output as JSON text; only
    the survey stage parses it.
    """

    __tablename__ = "stored_surveys"

    survey_key: Mapped[str] = mapped_column(Text, primary_key=True)
    image_sha256: Mapped[str] = mapped_column(String(SHA256_HEX_LENGTH))
    provider: Mapped[str] = mapped_column(String(PROVIDER_NAME_MAX_LENGTH))
    model: Mapped[str] = mapped_column(String(MODEL_NAME_MAX_LENGTH))
    temperature: Mapped[float | None] = mapped_column(Float)
    prompt_version: Mapped[str] = mapped_column(String(PROMPT_VERSION_MAX_LENGTH))
    schema_version: Mapped[int]
    reasoning_effort: Mapped[str | None] = mapped_column(String(REASONING_EFFORT_MAX_LENGTH))
    output_json: Mapped[str] = mapped_column(Text)
    called_at: Mapped[datetime] = mapped_column(UtcDateTime)
    input_tokens: Mapped[int]
    output_tokens: Mapped[int]
    call_duration_seconds: Mapped[float | None] = mapped_column(Float)


class ReviewDecisionRow(TableBase):
    """A row of `review_decisions`.

    See `app.domain.review.model.records.recorded_decisions.RecordedDecision`.

    `decision_number` counts a job's decisions from 1 in the order they were made, which is
    the order a page retry replays accepted edits in. Job and number are the primary key, and
    job and issue id are unique, so two decisions racing for the same number or the same issue
    cannot both be saved. `accepted_edits_json` is the JSON of
    `app.storage.formats.stored_score_edit.StoredAcceptedEdits`; it and `produced_score_version` are
    set exactly for an accept.
    """

    __tablename__ = "review_decisions"
    __table_args__ = (UniqueConstraint("job_id", "issue_id"),)

    job_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("jobs.id"), primary_key=True)
    decision_number: Mapped[int] = mapped_column(primary_key=True)
    issue_id: Mapped[str] = mapped_column(Text)
    kind: Mapped[DecisionKind] = mapped_column(_stored_as_value(DecisionKind))
    seen_score_version: Mapped[int]
    produced_score_version: Mapped[int | None]
    accepted_edits_json: Mapped[str | None] = mapped_column(Text)

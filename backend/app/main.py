"""FastAPI application entry point.

Importing this module reads the settings and configures logging once for the process, then
builds the served `app`. Tests that need a fresh application call `create_app` instead.
"""

from dataclasses import dataclass

from fastapi import FastAPI

from app.api.review.bar_signs import create_bar_signs_router
from app.api.review.checks import create_checks_router
from app.api.review.chord_notes import create_chord_notes_router
from app.api.review.history import create_history_router
from app.api.review.note_marks import create_note_marks_router
from app.api.review.notes import create_note_corrections_router, create_note_places_router
from app.api.review.review import create_review_router
from app.api.review.writer import create_writer_router
from app.api.shared.error_responses import register_error_handlers
from app.api.shared.unexpected_error_middleware import UnexpectedErrorMiddleware
from app.api.uploads.export import create_export_router
from app.api.uploads.jobs import create_jobs_router
from app.api.uploads.library import create_library_router
from app.api.uploads.options import create_upload_options_router
from app.api.uploads.part_sheets import create_part_sheets_router
from app.api.uploads.playback import create_playback_router
from app.api.uploads.reading_choice import create_reading_choice_router
from app.api.uploads.scan_placement import create_scan_placement_router
from app.api.uploads.voice_sheets import create_voice_sheet_router
from app.core.config import AppSettings, load_settings
from app.core.logging_setup import configure_logging
from app.exporters.sound.midi_settings import midi_settings_from_app_settings
from app.llm.providers.unconfigured_client import create_llm_client_or_stand_in
from app.services.checking.check_settings import review_check_settings_from_app_settings
from app.services.export.export_service import ExportService
from app.services.export.voice_sheet_service import VoiceSheetService
from app.services.jobs.job_service import JobService
from app.services.library.library_service import LibraryService
from app.services.part_sheets.part_sheet_service import PartSheetService
from app.services.part_sheets.scan_placement import ScanPlacementService
from app.services.review.note_corrections import NoteCorrectionService
from app.services.review.proposal_review import ProposalService
from app.services.review.review_service import ReviewService
from app.services.review.score_history import ScoreHistoryService
from app.services.review.selection_checks import (
    SelectionCheckDependencies,
    SelectionCheckService,
)
from app.services.review.writer_habits import WriterService
from app.services.survey.reading_choice_service import ReadingChoiceService
from app.storage.engine.database import create_database_engine, create_session_factory
from app.storage.engine.file_store import FileStore


def create_app(*, settings: AppSettings) -> FastAPI:
    """Build the application: error handling and routes.

    Has no global side effects, so tests can build as many applications as they need. The
    database is not migrated here: run `alembic upgrade head` before starting.

    Args:
        settings: The settings to use.
    """
    application = FastAPI(title="OpenScore AI", version="0.1.0")
    register_error_handlers(app=application)
    # Added last so it is the outermost of our middleware: errors raised in any other
    # middleware are answered by it too instead of leaking their text to the server log.
    application.add_middleware(UnexpectedErrorMiddleware)
    application.add_api_route(path="/api/health", endpoint=health, methods=["GET"])
    services = create_services(settings=settings)
    jobs_router = create_jobs_router(job_service=services.job_service, settings=settings)
    application.include_router(jobs_router)
    application.include_router(create_library_router(services.library_service))
    application.include_router(
        create_upload_options_router(offers_overnight_reading=settings.overnight_reading_enabled)
    )
    application.include_router(
        create_part_sheets_router(
            part_sheet_service=services.part_sheet_service,
            max_upload_bytes=settings.max_upload_bytes,
        )
    )
    application.include_router(
        create_scan_placement_router(scan_placement_service=services.scan_placement_service)
    )
    application.include_router(
        create_review_router(
            review_service=services.review_service, model_prices=settings.llm_model_prices
        )
    )
    _include_score_routes(application=application, services=services)
    application.include_router(create_export_router(services.export_service))
    application.include_router(create_playback_router(services.export_service))
    voice_sheet_service = VoiceSheetService(export_service=services.export_service)
    application.include_router(create_voice_sheet_router(voice_sheet_service))
    application.include_router(
        create_reading_choice_router(
            reading_choice_service=services.reading_choice_service,
            job_service=services.job_service,
            model_prices=settings.llm_model_prices,
        )
    )
    return application


def _include_score_routes(*, application: FastAPI, services: "AppServices") -> None:
    """The routes that read and change the score itself."""
    application.include_router(create_note_places_router(services.review_service))
    application.include_router(create_writer_router(writer_service=services.writer_service))
    application.include_router(create_note_corrections_router(services.note_correction_service))
    application.include_router(create_chord_notes_router(services.note_correction_service))
    application.include_router(create_note_marks_router(services.note_correction_service))
    application.include_router(create_bar_signs_router(services.note_correction_service))
    application.include_router(
        create_history_router(
            score_history_service=services.score_history_service,
            note_correction_service=services.note_correction_service,
        )
    )
    application.include_router(
        create_checks_router(
            selection_check_service=services.selection_check_service,
            proposal_service=services.proposal_service,
        )
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class AppServices:
    """The services behind the routes, sharing one database engine and file store.

    Attributes:
        job_service: Uploads and job status.
        library_service: The pieces and what the user writes about them.
        part_sheet_service: Further PDFs of single parts.
        scan_placement_service: Adding a further scan to the score.
        review_service: Review state, page images and the score as MusicXML.
        note_correction_service: The user's own corrections of notes.
        score_history_service: The changes of a job's score.
        export_service: Read jobs as MusicXML, MIDI and PDF downloads.
        reading_choice_service: The confirm step before a sheet is read.
        selection_check_service: Checks the user starts on selected bars.
        proposal_service: What the user does with their proposals.
        writer_service: Whose handwriting a piece is in.
    """

    job_service: JobService
    library_service: LibraryService
    part_sheet_service: PartSheetService
    scan_placement_service: ScanPlacementService
    review_service: ReviewService
    note_correction_service: NoteCorrectionService
    score_history_service: ScoreHistoryService
    export_service: ExportService
    reading_choice_service: ReadingChoiceService
    selection_check_service: SelectionCheckService
    proposal_service: ProposalService
    writer_service: WriterService


def create_services(*, settings: AppSettings) -> AppServices:
    """Connect the services to the database and the file store named in `settings`."""
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    file_store = FileStore(data_directory=settings.data_directory)
    job_service = JobService(
        session_factory=session_factory, file_store=file_store, settings=settings
    )
    review_service = ReviewService(
        session_factory=session_factory,
        file_store=file_store,
        check_settings=review_check_settings_from_app_settings(settings),
    )
    export_service = ExportService(
        session_factory=session_factory,
        midi_settings=midi_settings_from_app_settings(settings),
        musicxml_cache=review_service.musicxml_cache,
    )
    return AppServices(
        job_service=job_service,
        library_service=LibraryService(session_factory=session_factory),
        part_sheet_service=PartSheetService(
            session_factory=session_factory, file_store=file_store, settings=settings
        ),
        scan_placement_service=ScanPlacementService(session_factory=session_factory),
        review_service=review_service,
        note_correction_service=NoteCorrectionService(session_factory=session_factory),
        score_history_service=ScoreHistoryService(session_factory=session_factory),
        export_service=export_service,
        reading_choice_service=ReadingChoiceService(session_factory=session_factory),
        selection_check_service=SelectionCheckService(
            dependencies=SelectionCheckDependencies(
                session_factory=session_factory,
                file_store=file_store,
                review_service=review_service,
                settings=settings,
                llm_client=create_llm_client_or_stand_in(settings=settings),
            )
        ),
        proposal_service=ProposalService(session_factory=session_factory),
        writer_service=WriterService(session_factory=session_factory),
    )


def health() -> dict[str, str]:
    """Liveness check used by the frontend and deployment tooling."""
    return {"status": "ok"}


settings = load_settings()
configure_logging(settings=settings)
app = create_app(settings=settings)

"""FastAPI application entry point.

Importing this module reads the settings and configures logging once for the process, then
builds the served `app`. Tests that need a fresh application call `create_app()` instead.
"""

from fastapi import FastAPI

from app.api.error_responses import register_error_handlers
from app.api.jobs import create_jobs_router
from app.api.review import create_review_router
from app.api.unexpected_error_middleware import UnexpectedErrorMiddleware
from app.core.config import AppSettings, load_settings
from app.core.logging_setup import configure_logging
from app.services.job_service import JobService
from app.services.review_service import ReviewService, rule_check_settings_from_app_settings
from app.storage.database import create_database_engine, create_session_factory
from app.storage.file_store import FileStore


def create_app(*, settings: AppSettings | None = None) -> FastAPI:
    """Build the application: error handling and routes.

    Has no global side effects, so tests can build as many applications as they need. The
    database is not migrated here: run `alembic upgrade head` before starting.

    Args:
        settings: The settings to use; read from the environment when not given.
    """
    if settings is None:
        settings = load_settings()
    application = FastAPI(title="OpenScore AI", version="0.1.0")
    register_error_handlers(app=application)
    # Added last so it is the outermost of our middleware: errors raised in any other
    # middleware are answered by it too instead of leaking their text to the server log.
    application.add_middleware(UnexpectedErrorMiddleware)
    application.add_api_route(path="/api/health", endpoint=health, methods=["GET"])
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    file_store = FileStore(data_directory=settings.data_directory)
    job_service = JobService(
        session_factory=session_factory, file_store=file_store, settings=settings
    )
    jobs_router = create_jobs_router(
        job_service=job_service, max_upload_bytes=settings.max_upload_bytes
    )
    application.include_router(jobs_router)
    review_service = ReviewService(
        session_factory=session_factory,
        file_store=file_store,
        rule_check_settings=rule_check_settings_from_app_settings(settings),
    )
    application.include_router(create_review_router(review_service))
    return application


def health() -> dict[str, str]:
    """Liveness check used by the frontend and deployment tooling."""
    return {"status": "ok"}


settings = load_settings()
configure_logging(settings=settings)
app = create_app(settings=settings)

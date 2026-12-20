"""FastAPI application entry point."""

from fastapi import FastAPI

from app.api.error_responses import register_error_handlers
from app.core.config import load_settings
from app.core.logging_setup import configure_logging


def create_app() -> FastAPI:
    """Build the application: error handling and routes.

    Has no global side effects, so tests can build as many applications as they need. Logging
    is configured once, by the process that serves the application (see below).
    """
    application = FastAPI(title="OpenScore AI", version="0.1.0")
    register_error_handlers(app=application)
    application.add_api_route(path="/api/health", endpoint=health, methods=["GET"])
    return application


def health() -> dict[str, str]:
    """Liveness check used by the frontend and deployment tooling."""
    return {"status": "ok"}


settings = load_settings()
configure_logging(settings=settings)
app = create_app()

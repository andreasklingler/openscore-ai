"""FastAPI application entry point.

Importing this module reads the settings and configures logging once for the process, then
builds the served `app`. Tests that need a fresh application call `create_app()` instead.
"""

from fastapi import FastAPI

from app.api.error_responses import register_error_handlers
from app.api.unexpected_error_middleware import UnexpectedErrorMiddleware
from app.core.config import load_settings
from app.core.logging_setup import configure_logging


def create_app() -> FastAPI:
    """Build the application: error handling and routes.

    Has no global side effects, so tests can build as many applications as they need.
    """
    application = FastAPI(title="OpenScore AI", version="0.1.0")
    register_error_handlers(app=application)
    # Added last so it is the outermost of our middleware: errors raised in any other
    # middleware are answered by it too instead of leaking their text to the server log.
    application.add_middleware(UnexpectedErrorMiddleware)
    application.add_api_route(path="/api/health", endpoint=health, methods=["GET"])
    return application


def health() -> dict[str, str]:
    """Liveness check used by the frontend and deployment tooling."""
    return {"status": "ok"}


settings = load_settings()
configure_logging(settings=settings)
app = create_app()
